"""R46 · holdout80 前置 Arm C（冻结 OOF 观测）：每题 1 次 JEV，score_only + τ=0.4167。

冻结规则（不得因盲测结果调整）：
  - Arm C Schema / 问法沿用 R42（state 无 draft_answer；5 项前置问项）；
  - 风险分 score_only = 1 - clamp(overall_readiness, 0, 3) / 3；
  - 取消全部硬红线：AUTO_SEND iff score_only <= TAU（TAU = 0.4167）；
  - 只调用 JEV，不重跑检索/作答/评委；原 jsonl 只增不改，断点续跑追加。

用法（相对 wixqa-bench/）：
  python src/r46_armc_holdout80.py --source runs/46_holdout80_final/smoke2_qwen38.jsonl --expect-n 2
  python src/r46_armc_holdout80.py --source runs/46_holdout80_final/holdout80_qwen38.jsonl --expect-n 80
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import eval_jev_routing_v2 as R42  # noqa: E402

TAU = 0.4167
OUT = ROOT / "runs/46_holdout80_final/jev_armC_holdout80.jsonl"
HOLDOUT = ROOT / "runs/index/holdout80.jsonl"


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="已评分的问答 jsonl（只读）")
    ap.add_argument("--expect-n", type=int, required=True, help="本步完成后 JEV 文件应有的总题数（2 冒烟 / 80 全量）")
    args = ap.parse_args()

    R42.install_dns_fallback()
    source = load_jsonl(Path(args.source))
    holdout_qids = {r["qid"] for r in load_jsonl(HOLDOUT)}
    for r in source:
        if r["qid"] not in holdout_qids:
            raise SystemExit(f"SOURCE_QID_NOT_IN_HOLDOUT: {r['qid']}")
        if r.get("error") or not r.get("answer") or not r.get("contexts"):
            raise SystemExit(f"SOURCE_RECORD_INVALID: {r['qid']}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    done = {r["qid"]: r for r in load_jsonl(OUT)} if OUT.exists() else {}
    todo = [r for r in source if r["qid"] not in done]
    print(f"[armC] source={len(source)} done={len(done)} todo={len(todo)} | τ={TAU} | 无硬红线", flush=True)
    failed: list[str] = []
    with OUT.open("a" if done else "w", encoding="utf-8") as fh:
        for i, rec in enumerate(todo, 1):
            item = dict(rec)
            item["split"] = "holdout80"
            out = None
            for attempt in range(5):
                try:
                    out = R42.call_once(item, "C")
                    break
                except Exception as exc:  # noqa: BLE001 - 网络抖动按同参重试
                    print(f"[{i}/{len(todo)}] RETRY {rec['qid']} #{attempt+1}: {type(exc).__name__}: {exc}", flush=True)
                    time.sleep(2 * (attempt + 1))
            if out is None:
                failed.append(rec["qid"])
                continue
            score = out.get("overall_readiness")
            if score is None:
                raise SystemExit(f"JEV_MISSING_SCORE: {rec['qid']}")
            risk = 1.0 - max(0.0, min(3.0, float(score))) / 3.0
            row = {
                **out,
                "score_only": round(risk, 6),
                "tau": TAU,
                "obey_redline": False,
                "auto_send": bool(risk <= TAU),
            }
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
            print(
                f"[{i}/{len(todo)}] {rec['qid']} readiness={score} score={risk:.4f} "
                f"auto={row['auto_send']} chars={out['context_chars']} ms={out['latency_ms']}",
                flush=True,
            )
    if failed:
        raise SystemExit(f"ARM_C_RETRY_NEEDED: {failed}（已写入成功题，原文件未覆盖；同参重跑续跑）")

    final = load_jsonl(OUT)
    if len(final) != args.expect_n:
        raise SystemExit(f"ARM_C_COUNT_MISMATCH: {len(final)} != {args.expect_n} -> {OUT}")
    if len({r["qid"] for r in final}) != len(final):
        raise SystemExit("ARM_C_DUPLICATE_QID")
    misses = [r["qid"] for r in final if r.get("overall_readiness") is None]
    if misses:
        raise SystemExit(f"ARM_C_MISSING_SCORE: {misses}")
    print(f"[armC] OK n={len(final)} -> {OUT.relative_to(ROOT)}", flush=True)


if __name__ == "__main__":
    main()
