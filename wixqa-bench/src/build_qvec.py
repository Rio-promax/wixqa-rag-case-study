"""为 200 道离线题生成查询向量，供 eval_*_offline 使用。

输出格式与 qvec_bge_m3.jsonl 一致：每行 {"q": 问题原文, "v": [float...]}

用法：
    python src/build_qvec.py --model BAAI/bge-m3 --out data/cache/qvec_bge_m3.jsonl
    python src/build_qvec.py --model Qwen/Qwen3-Embedding-8B --out data/cache/qvec_qwen3_8b.jsonl
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import embed_bge_m3 as E  # noqa: E402

RAW = ROOT / "data" / "raw"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="BAAI/bge-m3")
    ap.add_argument("--limit-q", type=int, default=200)
    ap.add_argument("--out", required=True)
    ap.add_argument("--batch", type=int, default=16)
    args = ap.parse_args()

    rows = [json.loads(l) for l in (RAW / "wixqa_expertwritten.jsonl").open(encoding="utf-8") if l.strip()]
    qs = [r["question"] for r in rows[: args.limit_q]]
    key = E.load_key()
    base = E.DEFAULT_BASE

    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with out.open("w", encoding="utf-8") as f:
        for s in range(0, len(qs), args.batch):
            part = qs[s : s + args.batch]
            vecs = E.embed_batch(part, key, base, args.model, retries=4)
            for q, v in zip(part, vecs):
                f.write(json.dumps({"q": q, "v": [round(float(x), 6) for x in v]}) + "\n")
            print(f"  {min(s+args.batch, len(qs))}/{len(qs)}", end="\r", flush=True)
    print(f"\n完成 {len(qs)} 条 | {time.time()-t0:.0f}s | 维度 {len(vecs[0])} → {out}")


if __name__ == "__main__":
    main()
