"""把 CA1 的 250 字块切到句子，作为句子级索引的单元。

单元规则：
  - 按 (?<=[.!?])\\s+ 断句
  - 不足 40 字符的碎片并入下一句；末尾碎片并入上一句
  - 每句前缀沿用块的前缀格式 [篇名 > 节名]，保证短句知道自己讲什么
  - 保留到块与节的映射：sid -> chunk_idx -> sec_id

输出：data/cache/sent_ca1.jsonl
用法：python src/build_sent_index.py
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache"
MIN_CHARS = 40


def split_sentences(body: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", body or "") if p.strip()]
    if not parts:
        return []
    out: list[str] = []
    buf = ""
    for p in parts:
        buf = f"{buf} {p}".strip() if buf else p
        if len(buf) >= MIN_CHARS:
            out.append(buf)
            buf = ""
    if buf:
        if out:
            out[-1] = f"{out[-1]} {buf}"
        else:
            out.append(buf)
    return out


def main() -> None:
    ca1 = [json.loads(l) for l in (CACHE / "chunks_ca1_250.jsonl").open(encoding="utf-8") if l.strip()]
    rows: list[dict] = []
    for ci, c in enumerate(ca1):
        for si, s in enumerate(split_sentences(c["body"])):
            rows.append({
                "sid": len(rows),
                "chunk_idx": ci,
                "sent_seq": si,
                "article_id": c["article_id"],
                "sec_id": c["sec_id"],
                "seq": c["seq"],
                "path": c["path"],
                "body": s,
                "text": f"[{c['path']}] {s}",
            })

    out = CACHE / "sent_ca1.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    lens = sorted(len(r["body"]) for r in rows)
    per_chunk = Counter(r["chunk_idx"] for r in rows)
    print(f"块 {len(ca1)} → 句 {len(rows)}（放大 {len(rows)/len(ca1):.1f}×）")
    print(f"句长 p10/p50/p90/p99/max = {lens[len(lens)//10]}/{lens[len(lens)//2]}/"
          f"{lens[int(len(lens)*.9)]}/{lens[int(len(lens)*.99)]}/{lens[-1]}")
    print(f"每块句数 p50/p90/max = {sorted(per_chunk.values())[len(per_chunk)//2]}/"
          f"{sorted(per_chunk.values())[int(len(per_chunk)*.9)]}/{max(per_chunk.values())}")
    print(f"→ {out}")


if __name__ == "__main__":
    main()
