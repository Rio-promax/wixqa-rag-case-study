"""构建 CA1 / CA2 两套块清单（纯标准库）。

CA1：250 字块（来自 chunks_250.jsonl），尾块 <150 并入前块；
     每块带 [篇名 > 节名] 前缀；窗口 ±1 只能取同一 h2 节内的块。
CA2：h2 整节作为父块，一节一块，text 带同样的前缀。

两套共用 sec_id（article_id + 连续同 path 的节序号），便于对齐。

用法：
    python src/build_ca_chunks.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache"
SRC = CACHE / "chunks_250.jsonl"
OUT_CA1 = CACHE / "chunks_ca1_250.jsonl"
OUT_CA2 = CACHE / "chunks_ca2_section.jsonl"
TAIL_MIN = 150


def sec_id_of(article_id: str, sec_seq: int) -> str:
    h = hashlib.sha1(f"{article_id}#{sec_seq}".encode()).hexdigest()[:12]
    return f"{article_id[:8]}-{sec_seq}-{h}"


def split_runs(blocks: list[dict]) -> list[list[dict]]:
    """按连续相同的 path 切节，避免同名 h2 被错误合并。"""
    runs: list[list[dict]] = []
    for b in blocks:
        if runs and runs[-1][-1]["path"] == b["path"]:
            runs[-1].append(b)
        else:
            runs.append([b])
    return runs


def main() -> None:
    rows = [json.loads(l) for l in SRC.open(encoding="utf-8") if l.strip()]
    rows = [r for r in rows if r["body"].strip()]
    by_art: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_art[r["article_id"]].append(r)

    ca1: list[dict] = []
    ca2: list[dict] = []
    merged = 0
    for aid, blocks in by_art.items():
        blocks.sort(key=lambda x: x["seq"])
        seq = 0
        for si, run in enumerate(split_runs(blocks)):
            sid = sec_id_of(aid, si)
            path = run[0]["path"]
            work = [dict(x) for x in run]
            if len(work) > 1 and len(work[-1]["body"]) < TAIL_MIN:
                work[-2]["body"] = work[-2]["body"].rstrip() + " " + work[-1]["body"].strip()
                work[-2]["merged_tail"] = True
                work.pop()
                merged += 1
            for b in work:
                body = b["body"].strip()
                ca1.append(
                    {
                        "idx": len(ca1),
                        "article_id": aid,
                        "seq": seq,
                        "sec_id": sid,
                        "sec_seq": si,
                        "path": path,
                        "kind": "ca1",
                        "body": body,
                        "text": f"[{path}] {body}" if path else body,
                        "reuse_idx": None if b.get("merged_tail") else b["idx"],
                    }
                )
                seq += 1
            body2 = " ".join(x["body"].strip() for x in work if x["body"].strip())
            ca2.append(
                {
                    "idx": len(ca2),
                    "article_id": aid,
                    "seq": si,
                    "sec_id": sid,
                    "sec_seq": si,
                    "path": path,
                    "kind": "ca2",
                    "body": body2,
                    "text": f"[{path}] {body2}" if path else body2,
                }
            )

    for p, data in ((OUT_CA1, ca1), (OUT_CA2, ca2)):
        with p.open("w", encoding="utf-8") as f:
            for r in data:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    lens = sorted(len(x["body"]) for x in ca1)
    slens = sorted(len(x["body"]) for x in ca2)
    reuse = sum(1 for x in ca1 if x["reuse_idx"] is not None)
    print(f"CA1 {len(ca1)} 块（复用旧向量 {reuse}，需重算 {len(ca1)-reuse}）")
    print(f"  块长 p50={lens[len(lens)//2]} p90={lens[int(len(lens)*.9)]} max={lens[-1]} | 尾块合并 {merged}")
    print(f"CA2 {len(ca2)} 节 | 节长 p50={slens[len(slens)//2]} p90={slens[int(len(slens)*.9)]} max={slens[-1]}")
    print(f"→ {OUT_CA1.name} / {OUT_CA2.name}", file=sys.stderr)


if __name__ == "__main__":
    main()
