"""离线评估：给定块清单 + bge-m3 向量，算 hit@10 / 全命中 / 答案句可见率。

可见率有两种口径：
- solo：只喂命中块
- neighbor：命中块 ±1 邻块（同文章），受 3000 字预算约束

有 numpy 用 numpy，没有就退回纯标准库（慢但能跑）。

用法：
    python src/eval_emb_offline.py --chunks data/cache/chunks_h2_800_1500.jsonl \
        --vec data/cache/emb_bge_m3_h2_26774 --limit-q 200
"""
from __future__ import annotations

import argparse
import json
import operator
import re
import sys
import time
from array import array
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import embed_bge_m3 as E  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"

TOK = re.compile(r"[a-z0-9]+")
STOP = set(
    "the a an to how do i my me in of and on for is are can you your with what it this that be or at from "
    "when where which there their not no if by as we our us so than then them they he she his her".split()
)


def tokenize(t: str) -> list[str]:
    return TOK.findall(t.lower())


def qtokens(t: str) -> set[str]:
    return {x for x in tokenize(t) if x not in STOP and len(x) > 1}


def load_vec(prefix: Path, n: int, dim: int):
    raw = prefix.with_suffix(".f32").read_bytes()
    assert len(raw) == n * dim * 4, f"向量文件大小不符：{len(raw)} != {n*dim*4}"
    try:
        import numpy as np

        return np.frombuffer(raw, dtype="float32").reshape(n, dim), "numpy"
    except ImportError:
        arr = array("f")
        arr.frombytes(raw)
        return arr, "stdlib"


def dot(a, b) -> float:
    return float(sum(map(operator.mul, a, b)))


def normalize_rows(m):
    try:
        import numpy as np

        norms = np.linalg.norm(m, axis=1, keepdims=True)
        return m / np.maximum(norms, 1e-9)
    except ImportError:
        out = []
        for i in range(len(m) // 1024):
            row = m[i * 1024 : (i + 1) * 1024]
            nrm = (sum(x * x for x in row)) ** 0.5 or 1e-9
            out.append([x / nrm for x in row])
        return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunks", required=True)
    ap.add_argument("--vec", required=True, help="不带扩展名的向量前缀")
    ap.add_argument("--questions", default=str(RAW / "wixqa_expertwritten.jsonl"))
    ap.add_argument("--limit-q", type=int, default=200)
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--budget", type=int, default=3000)
    ap.add_argument("--query-cache", default="data/cache/qvec_bge_m3.jsonl")
    args = ap.parse_args()

    chunks = [json.loads(l) for l in Path(args.chunks).open(encoding="utf-8") if l.strip()]
    meta = json.loads(Path(args.vec).with_suffix(".meta.json").read_text(encoding="utf-8"))
    n, dim = meta["n"], meta["dim"]
    assert n == len(chunks), f"向量 {n} 条与块 {len(chunks)} 条不匹配"

    qs = [json.loads(l) for l in Path(args.questions).open(encoding="utf-8") if l.strip()][: args.limit_q]
    print(f"块 {n} | 题 {len(qs)} | k={args.k} | 向量模型 {meta['model']}")

    vecs, backend = load_vec(Path(args.vec), n, dim)
    print(f"后端 {backend}")

    # 题向量：带缓存，避免重复调 API
    cache_path = ROOT / args.query_cache
    cache: dict[str, list[float]] = {}
    if cache_path.exists():
        for line in cache_path.open(encoding="utf-8"):
            r = json.loads(line)
            cache[r["q"]] = r["v"]
    key = E.load_key()
    missing = [q for q in qs if q["question"] not in cache]
    if missing:
        print(f"题向量待算 {len(missing)} 条")
        for i in range(0, len(missing), 16):
            batch = [q["question"] for q in missing[i : i + 16]]
            for q, v in zip(missing[i : i + 16], E.embed_batch(batch, key, E.DEFAULT_BASE, meta["model"])):
                cache[q["question"]] = v
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with cache_path.open("w", encoding="utf-8") as f:
            for q, v in cache.items():
                f.write(json.dumps({"q": q, "v": v}) + "\n")

    by_article: dict[str, list[int]] = {}
    for i, c in enumerate(chunks):
        by_article.setdefault(c["article_id"], []).append(i)

    t0 = time.time()
    hit_any = hit_all = 0
    vis_solo = vis_nb = 0.0
    nvis = 0
    for qi, q in enumerate(qs):
        qv = cache[q["question"]]
        try:
            import numpy as np

            scores = vecs @ (np.asarray(qv, dtype="float32") / (np.linalg.norm(qv) or 1e-9))
            order = scores.argsort()[::-1].tolist()
        except ImportError:
            qn = (sum(x * x for x in qv)) ** 0.5 or 1e-9
            qq = [x / qn for x in qv]
            sc = [dot(vecs[i * dim : (i + 1) * dim], qq) for i in range(n)]
            order = sorted(range(n), key=lambda i: -sc[i])

        picked, seen = [], set()
        for i in order:
            aid = chunks[i]["article_id"]
            if aid in seen:
                continue
            seen.add(aid)
            picked.append(aid)
            if len(picked) >= args.k:
                break

        gold = set(q["article_ids"])
        hit_any += bool(gold & set(picked))
        hit_all += gold <= set(picked)

        # 可见率：答案句能否在喂入的上下文里找到（≥50% 实词重合）
        ans = (q["answer"] or "").strip()
        if ans and gold:
            sents = [s for s in re.split(r"(?<=[.!?])\s+", ans) if len(s) > 20]
            if sents:
                def collect(neighbor: bool) -> str:
                    parts, used = [], 0
                    for i in order[:400]:
                        c = chunks[i]
                        if c["article_id"] not in gold:
                            continue
                        idxs = [i]
                        if neighbor:  # 命中块 ±1 邻块（同文章）
                            sibs = by_article[c["article_id"]]
                            p = sibs.index(i)
                            idxs = [x for x in (
                                sibs[p - 1] if p > 0 else None,
                                i,
                                sibs[p + 1] if p + 1 < len(sibs) else None,
                            ) if x is not None]
                        for x in idxs:
                            t = chunks[x]["body"]
                            if used + len(t) > args.budget:
                                continue
                            parts.append(t)
                            used += len(t)
                        if used >= args.budget * 0.9:
                            break
                    return " ".join(parts)

                def visible(ctx: str) -> float:
                    ctx_t = set(tokenize(ctx))
                    return sum(
                        1 for x in sents
                        if len(qtokens(x) & ctx_t) / max(1, len(qtokens(x))) >= 0.5
                    ) / len(sents)

                nvis += 1
                vis_solo += visible(collect(False))
                vis_nb += visible(collect(True))
        if (qi + 1) % 20 == 0:
            print(f"  {qi+1}/{len(qs)} 题 | {time.time()-t0:.0f}s", end="\r")

    m = len(qs)
    print()
    print(f"hit@{args.k}      {hit_any/m:.3f}")
    print(f"全命中        {hit_all/m:.3f}")
    print(f"可见率(单块)   {vis_solo/max(1,nvis):.3f}")
    print(f"可见率(±1邻块) {vis_nb/max(1,nvis):.3f}")
    print(f"耗时 {time.time()-t0:.0f}s | nvis={nvis}")


if __name__ == "__main__":
    main()
