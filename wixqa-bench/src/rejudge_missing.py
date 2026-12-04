"""补齐评审失败（judge_error）的记录，只重跑评分，不重新作答。

用法：
    python src/rejudge_missing.py --file runs/12_CA_offline/ca1_k15_nonorm.jsonl
"""
from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import config as C
import metrics


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--model", default=C.JUDGE_MODEL)
    ap.add_argument("--samples", type=int, default=3)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--tries", type=int, default=5)
    args = ap.parse_args()

    path = Path(args.file)
    recs = [json.loads(l) for l in path.open(encoding="utf-8") if l.strip()]

    def bad(r: dict) -> bool:
        m = r.get("metrics") or {}
        return any(m.get(k) is None for k in ("factuality", "context_recall", "groundedness"))

    todo = [r for r in recs if bad(r)]
    print(f"总 {len(recs)} 条，待补 {len(todo)} 条 | 模型 {args.model} | 并发 {args.workers}", flush=True)
    if not todo:
        return

    client = C.make_client()
    fixed: dict[str, dict] = {}

    def work(r: dict) -> None:
        for attempt in range(args.tries):
            out = metrics.score_item(client, r, args.model, samples=args.samples)
            m = out["metrics"]
            if all(m.get(k) is not None for k in ("factuality", "context_recall", "groundedness")):
                fixed[r["qid"]] = out
                print(f"  ok {r['qid']}", flush=True)
                return
            print(f"  retry {r['qid']} #{attempt+1}", flush=True)
            time.sleep(2 + attempt)
        print(f"  FAIL {r['qid']}", flush=True)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(work, todo))

    merged = [fixed.get(r["qid"], r) for r in recs]
    tmp = path.with_suffix(".rejudged.jsonl")
    with tmp.open("w", encoding="utf-8") as f:
        for r in merged:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    left = sum(1 for r in merged if bad(r))
    print(f"补完 {len(fixed)}/{len(todo)}，仍缺 {left} → {tmp}", flush=True)


if __name__ == "__main__":
    main()
