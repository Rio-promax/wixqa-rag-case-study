"""把 A3 生成的问句拼进块文本，供重新嵌入。

规则：text = "[篇名 > 节名] 正文 || Q: q1 | q2 | q3"
- 问句只来自节名（不看正文），每节最多 3 条
- 没有生成到的节，退回原文，并在统计里标出覆盖率

用法：python src/build_d2q_chunks.py
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache"


def main() -> None:
    ca1 = [json.loads(l) for l in (CACHE / "chunks_ca1_250.jsonl").open(encoding="utf-8") if l.strip()]
    qs: dict[str, list[str]] = {}
    p = CACHE / "section_questions.jsonl"
    for l in p.open(encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            qs[r["sec_id"]] = r["qs"]

    out = CACHE / "chunks_ca1_d2q.jsonl"
    hit = 0
    lens_before = 0
    lens_after = 0
    with out.open("w", encoding="utf-8") as f:
        for c in ca1:
            q = qs.get(c["sec_id"])
            text = c["text"]
            if q:
                hit += 1
                text = text + " || Q: " + " | ".join(q)
            lens_before += len(c["text"])
            lens_after += len(text)
            rr = dict(c)
            # text = 带问句版，只用于算向量；text_orig = 原版，用于 BM25 / rerank / 喂入。
            # 三者若混用，reranker 会因为问句与 query 高度相似而给假高分。
            rr["text"] = text
            rr["text_orig"] = c["text"]
            f.write(json.dumps(rr, ensure_ascii=False) + "\n")

    print(f"块 {len(ca1)} | 有问句的块 {hit}（{hit/len(ca1):.1%}）")
    print(f"文本总长 {lens_before} → {lens_after}（{lens_after/lens_before:.2f}×）")
    print(f"→ {out}")


if __name__ == "__main__":
    main()
