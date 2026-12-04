"""BM25 索引窗口对照：250 / 600 / 700 / 900 / 1200 / 整篇。

问题：把 BM25 的索引窗口压到与向量同量级（600–900 字），是否会掉分？
口径：块级 BM25 → max-pool 到文章 → 文章级全命中（k=10）；dense 固定用 250 字块向量 + 原句。

用法：
    python src/exp_window.py                     # 全部窗口
    python src/exp_window.py --sizes 600,0       # 指定窗口，0 = 整篇
    python src/exp_window.py --sizes 600,0 --detail   # 额外输出逐题明细与 McNemar
"""
from __future__ import annotations

import argparse
import json
import math
import re
import time
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache"
RAW = ROOT / "data" / "raw"
OUT = ROOT / "runs" / "18_window_size"

# 复用已验证的实现
import sys

sys.path.insert(0, str(ROOT / "src"))
from exp_paper3 import BM25, article_ranks, load_vec, read_jsonl, rrf_merge, tokenize_split  # noqa: E402


SENT = re.compile(r"(?<=[.!?])\s+|\n+")


def chunk_text(text: str, size: int) -> list[str]:
    """按句子边界累积到 size 字符切块；不切断句子。"""
    if len(text) <= size:
        return [text]
    parts, buf, cur = [], [], 0
    for s in SENT.split(text):
        if not s:
            continue
        if cur + len(s) > size and buf:
            parts.append(" ".join(buf))
            buf, cur = [s], len(s)
        else:
            buf.append(s)
            cur += len(s) + 1
    if buf:
        parts.append(" ".join(buf))
    return parts


def top_articles(scores: np.ndarray, ids: list[str], k: int = 10, scan: int = 6000) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for i in np.argsort(-scores)[:scan]:
        a = ids[i]
        if a in seen:
            continue
        seen.add(a)
        out.append(a)
        if len(out) >= k:
            break
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", default="250,600,700,900,1200,0", help="逗号分隔，0=整篇")
    ap.add_argument("--detail", action="store_true", help="输出逐题明细并做 McNemar")
    args = ap.parse_args()
    sizes = [int(x) for x in args.sizes.split(",") if x.strip()]

    OUT.mkdir(parents=True, exist_ok=True)
    qs = read_jsonl(RAW / "wixqa_expertwritten.jsonl")
    for i, q in enumerate(qs):
        q["qid"] = f"expertwritten-{i:04d}"

    sub = {r["qid"]: r for r in read_jsonl(ROOT / "runs" / "17_subagent_terms" / "terms.jsonl")}
    kb = {str(r["id"]): r for r in read_jsonl(RAW / "wix_kb_corpus.jsonl")}
    kb_ids = sorted(kb)

    # dense 侧固定：250 字块 + 原句
    ca1 = read_jsonl(CACHE / "chunks_ca1_250.jsonl")
    ids1 = [c["article_id"] for c in ca1]
    V = load_vec(CACHE / "emb_ca1_250")
    qvec = {r["q"]: np.asarray(r["v"], dtype="float32") for r in read_jsonl(CACHE / "qvec_bge_m3.jsonl")}

    dense_rank: dict[str, list[str]] = {}
    for q in qs:
        v = qvec[q["question"]]
        v = v / (np.linalg.norm(v) or 1e-9)
        dense_rank[q["qid"]] = article_ranks(V @ v, ids1, depth=300)

    report: dict[str, dict] = {}
    hits: dict[str, dict[str, list[bool]]] = {}

    for size in sizes:
        name = "article" if size == 0 else f"c{size}"
        t0 = time.time()
        if size == 0:
            chunk_ids = [kb_ids[i] for i in range(len(kb_ids))]
            texts = [kb[a]["contents"] for a in kb_ids]
        else:
            chunk_ids, texts = [], []
            for a in kb_ids:
                for piece in chunk_text(kb[a]["contents"], size):
                    chunk_ids.append(a)
                    texts.append(piece)
        bm = BM25(texts, tokenize_split)
        build_s = time.time() - t0
        per_art = len(texts) / max(1, len(kb_ids))

        arm = {
            "chunks": len(texts),
            "chunks_per_article": round(per_art, 2),
            "vocab": len(bm.post),
            "build_s": round(build_s, 1),
            "orig_all": 0,
            "orig_any": 0,
            "exp_all": 0,
            "exp_any": 0,
            "rrf_orig": 0,
            "rrf_exp": 0,
        }
        for q in qs:
            gold = set(q["article_ids"])
            qid = q["qid"]
            expanded = sub[qid]["expanded"]

            b_orig = article_ranks(bm.scores(q["question"]), chunk_ids, depth=300)
            b_exp = article_ranks(bm.scores(expanded), chunk_ids, depth=300)

            arm["orig_all"] += gold <= set(b_orig[:10])
            arm["orig_any"] += bool(gold & set(b_orig[:10]))
            arm["exp_all"] += gold <= set(b_exp[:10])
            arm["exp_any"] += bool(gold & set(b_exp[:10]))
            arm["rrf_orig"] += gold <= set(rrf_merge([dense_rank[qid], b_orig], [1.0, 1.0])[:10])
            arm["rrf_exp"] += gold <= set(rrf_merge([dense_rank[qid], b_exp], [1.0, 1.0])[:10])

            if args.detail:
                hits.setdefault(name, {"bm25_exp": []})["bm25_exp"].append(gold <= set(b_exp[:10]))

        for k in ("orig_all", "orig_any", "exp_all", "exp_any", "rrf_orig", "rrf_exp"):
            arm[k] = round(arm[k] / len(qs), 3)
        report[name] = arm
        print(
            f"{name:8s} chunks={arm['chunks']:6d} ({per_art:5.2f}/篇) vocab={arm['vocab']:6d} "
            f"{arm['build_s']:5.1f}s | 原句 {arm['orig_all']:.3f} | 补词 {arm['exp_all']:.3f} | "
            f"RRF原 {arm['rrf_orig']:.3f} | RRF补 {arm['rrf_exp']:.3f}",
            flush=True,
        )

    (OUT / "results.json").write_text(
        json.dumps({"sizes": report, "n": len(qs)}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\nwrote", OUT / "results.json")

    if args.detail and "article" in hits:
        base = hits["article"]["bm25_exp"]
        print("\n配对检验（BM25+补词，对各窗口 vs 整篇）")
        for name, h in hits.items():
            if name == "article":
                continue
            cur = h["bm25_exp"]
            b = sum(1 for i in range(len(cur)) if not cur[i] and base[i])
            c = sum(1 for i in range(len(cur)) if cur[i] and not base[i])
            n = b + c
            if n == 0:
                p = 1.0
            else:
                k = min(b, c)
                p = min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2**n)
            print(f"  {name:8s} 整篇赢 {b:2d}  本窗口赢 {c:2d}  p={p:.3f}")
        (OUT / "paired.json").write_text(
            json.dumps({k: v["bm25_exp"] for k, v in hits.items()}, ensure_ascii=False), encoding="utf-8"
        )
        print("wrote", OUT / "paired.json")


if __name__ == "__main__":
    main()
