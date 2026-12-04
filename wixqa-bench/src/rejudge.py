"""读取已有端到端 jsonl，只重跑评审（不重跑问答），输出到新文件。

用法：
    python src/rejudge.py --in runs/29_v4_3/r.jsonl --out runs/29_v4_3/r_rejudged.jsonl `
        --judge-model ... --judge-base ... --judge-key ... --judge-samples 3 --g-samples 1
"""
from __future__ import annotations

import argparse
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from openai import OpenAI

import config as C
import metrics


def main() -> None:
    ap = argparse.ArgumentParser(description="离线重评已有端到端 jsonl（绝不覆盖原文件）")
    ap.add_argument("--in", dest="inp", required=True, help="输入端到端 jsonl")
    ap.add_argument("--out", required=True, help="输出 jsonl（不能与 --in 同路径）")
    ap.add_argument("--judge-model", default=os.getenv("WB_JUDGE_MODEL", C.JUDGE_MODEL))
    ap.add_argument("--judge-base", default=os.getenv("WB_JUDGE_BASE", ""))
    ap.add_argument("--judge-key", default=os.getenv("WB_JUDGE_KEY", ""))
    ap.add_argument("--judge-samples", type=int, default=3, help="Factuality 评审次数")
    ap.add_argument("--g-samples", type=int, default=1, help="Groundedness 评审次数")
    ap.add_argument("--skip-cr", action="store_true", help="跳过 Context Recall（沿用或留空）")
    ap.add_argument("--keep-cr", action="store_true", help="与 --skip-cr 配合：保留原记录里的 context_recall")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    in_path = Path(args.inp)
    out_path = Path(args.out)
    if not in_path.exists():
        raise SystemExit(f"输入文件不存在：{in_path}")
    if in_path.resolve() == out_path.resolve():
        raise SystemExit("严禁覆盖原文件：--out 必须与 --in 不同")

    recs = [json.loads(l) for l in in_path.open(encoding="utf-8") if l.strip()]
    done_map: dict[str, dict] = {}
    if out_path.exists():
        for l in out_path.open(encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                done_map[r["qid"]] = r
        print(f"[resume] 已有 {len(done_map)}/{len(recs)} 条，跳过已完成", flush=True)

    j_base = (args.judge_base or C.OPENAI_BASE_URL or "").strip() or None
    j_key = (args.judge_key or C.OPENAI_API_KEY or "").strip() or None
    client = OpenAI(api_key=j_key, base_url=j_base) if (args.judge_base or args.judge_key) else C.make_client()

    todo = [r for r in recs if r["qid"] not in done_map]
    print(
        f"[rejudge] {len(todo)}/{len(recs)} 待评 | {args.judge_model} @ {j_base or 'openai-default'} "
        f"| F×{args.judge_samples} G×{args.g_samples} CR={'skip' if args.skip_cr else '1'}",
        flush=True,
    )

    lock = threading.Lock()
    cnt = [0]

    def work(r: dict) -> dict:
        old_m = r.get("metrics") or {}
        out = metrics.score_item(
            client, r, args.judge_model,
            samples=args.judge_samples, g_samples=args.g_samples, skip_cr=args.skip_cr,
        )
        if args.skip_cr and args.keep_cr and old_m.get("context_recall") is not None:
            out["metrics"]["context_recall"] = old_m["context_recall"]
            out["metrics"]["context_recall_reason"] = old_m.get("context_recall_reason", "reused")
        with lock:
            cnt[0] += 1
            if cnt[0] % 5 == 0 or cnt[0] == len(todo):
                print(f"  rejudge {cnt[0]}/{len(todo)}", flush=True)
        return out

    if todo:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            for out in pool.map(work, todo):
                done_map[out["qid"]] = out

    out_path.parent.mkdir(parents=True, exist_ok=True)
    ordered = [done_map[r["qid"]] for r in recs]
    with out_path.open("w", encoding="utf-8") as fh:
        for r in ordered:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    def avg(vals):
        vals = [v for v in vals if v is not None]
        return sum(vals) / len(vals) if vals else float("nan")

    ms = [r["metrics"] for r in ordered]
    j_pt = sum((r.get("judge_usage") or {}).get("prompt_tokens", 0) for r in ordered)
    j_ct = sum((r.get("judge_usage") or {}).get("completion_tokens", 0) for r in ordered)
    print(
        f"[done] n={len(ordered)} | F={avg([x['factuality'] for x in ms]):.4f} "
        f"| CR={avg([x['context_recall'] for x in ms]):.4f} "
        f"| G={avg([x.get('groundedness') for x in ms]):.4f} "
        f"| judge_tokens(in={j_pt}, out={j_ct}, total={j_pt + j_ct}) -> {out_path}"
    )


if __name__ == "__main__":
    main()
