"""向量核实：同一套切分方案，换成 dense embedding 后结论是否还成立。

之前 hit / 可见率都是 BM25 词面检索算的。这个脚本用 text-embedding-v3 重算一遍，
确认「结构切分不如字数切分」到底是切分的问题，还是 BM25 的问题。

用法：python src/probe_dense.py
缓存：data/cache/emb_probe_<name>_<n>.npz，重跑不重复花钱。
"""
from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402
from corpus import chunk_articles, load_qa, tokenize  # noqa: E402
from probe_structure_chunks import STOP, Leaf, _seen, build_leaves, load_kb_raw  # noqa: E402

MODEL = "text-embedding-v3"
BATCH = 10  # DashScope text-embedding-v3 单次 input 上限 10 条
WORKERS = 8


def embed_texts(texts: list[str], tag: str) -> np.ndarray:
    cache = C.CACHE_DIR / f"emb_probe_{tag}_{len(texts)}_{MODEL}.npz"
    if cache.exists():
        arr = np.load(cache)["v"]
        if arr.shape[0] == len(texts):
            print(f"  [cache] {tag} {arr.shape}")
            return arr
    cl = C.make_client()
    batches = [(s, texts[s : s + BATCH]) for s in range(0, len(texts), BATCH)]
    out: list[list[float] | None] = [None] * len(texts)

    def work(item):
        s, batch = item
        for attempt in range(4):
            try:
                r = cl.embeddings.create(
                    model=MODEL, input=[t[:4000] or " " for t in batch], dimensions=1024
                )
                for j, d in enumerate(r.data):
                    out[s + j] = d.embedding
                return len(batch)
            except Exception as e:  # noqa: BLE001
                if attempt == 3:
                    raise
                print(f"  retry {s}: {str(e)[:80]}")
        return 0

    with ThreadPoolExecutor(WORKERS) as ex:
        done = 0
        for n in ex.map(work, batches):
            done += n
            print(f"  embedding {done}/{len(texts)}", end="\r")
    print()
    v = np.array(out, dtype="float32")
    np.savez_compressed(cache, v=v)
    return v


def qvecs(qs):
    return embed_texts([q["question"] for q in qs], "queries")


def hit_at(V: np.ndarray, leaves: list[Leaf], Q: np.ndarray, qs, k: int):
    sims = V @ Q.T / (np.linalg.norm(V, axis=1)[:, None] * np.linalg.norm(Q, axis=1)[None, :] + 1e-9)
    any_hit = all_hit = 0
    aids = np.array([c.article_id for c in leaves])
    for j, q in enumerate(qs):
        s = sims[:, j]
        order = s.argsort()[::-1]
        best: dict[str, float] = {}
        for i in order:
            a = aids[i]
            if a not in best:
                best[a] = s[i]
            if len(best) >= k:
                break
        gold = set(q["article_ids"])
        any_hit += bool(gold & set(best))
        all_hit += gold <= set(best)
    return any_hit / len(qs), all_hit / len(qs), sims


def visible(sims, leaves, qs, budget=3000):
    aids = [c.article_id for c in leaves]
    total, n = 0.0, 0
    for j, q in enumerate(qs):
        ans = (q.get("answer") or "").strip()
        gold = set(q["article_ids"])
        if not ans or not gold:
            continue
        order = sims[:, j].argsort()[::-1]
        parts, used = [], 0
        for i in order[:2000]:
            if aids[i] not in gold:
                continue
            t = leaves[i].body
            if used + len(t) > budget:
                continue
            parts.append(t)
            used += len(t)
            if used >= budget * 0.9:
                break
        ctx = set(tokenize(" ".join(parts)))
        sents = [x for x in re.split(r"(?<=[.!?])\s+", ans) if len(x) > 20]
        if not sents:
            continue
        n += 1
        total += sum(1 for x in sents if _seen(x, ctx)) / len(sents)
    return total / max(1, n), n


def main() -> None:
    kb = load_kb_raw()
    qs = load_qa("expertwritten")
    kb_simple = {
        k: {"url": v["url"], "contents": v["contents"], "article_type": v["article_type"]}
        for k, v in kb.items()
    }
    base = [Leaf(c.article_id, "", c.text, c.text, c.text)
            for c in chunk_articles(kb_simple, size=C.CHUNK_SIZE, overlap=C.CHUNK_OVERLAP)]
    variants = {"字数切": base, "h2叶子": build_leaves(kb, "h2"), "h4叶子": build_leaves(kb, "h4")}

    print(f"模型 {MODEL} | 题 {len(qs)}")
    Q = qvecs(qs)
    print(f"{'方案':<10}{'块数':>8}{'hit@5':>7}{'hit@10':>8}{'全命中':>8}{'可见率':>8}")
    for name, leaves in variants.items():
        V = embed_texts([c.text for c in leaves], name)
        h5, _, _ = hit_at(V, leaves, Q, qs, 5)
        h10, hall, sims = hit_at(V, leaves, Q, qs, 10)
        v, n = visible(sims, leaves, qs)
        print(f"{name:<10}{len(leaves):>8}{h5:>7.3f}{h10:>8.3f}{hall:>8.3f}{v:>8.3f}")
    print(f"\n可见率 n={n}（条件口径：只在金标文章内选块，等价于假定文章已召回）")


if __name__ == "__main__":
    main()
