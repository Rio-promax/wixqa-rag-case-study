"""父子块回填时，喂「整节」还是「命中位置附近的定长窗口」？

不重新 embedding，复用已缓存的 h2 叶子向量（21504 块，text-embedding-v3）。
用 query 实词密度在命中块内定位最佳窗口，比较：
  whole  整节回填（父块 = h2 节全文）
  win600 / win1000  命中位置 ± 的定长窗口
  head1000  块前 1000 字（现行硬截断基线）

可见率口径与 probe_dense.visible 一致：金标答案句实词 ≥50% 出现在上下文。
用法：python src/probe_window.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402
from corpus import load_qa, tokenize  # noqa: E402
from probe_structure_chunks import _qtokens, _seen, build_leaves, load_kb_raw  # noqa: E402


def load_vecs():
    V = np.load(C.CACHE_DIR / "emb_probe_h2叶子_21504_text-embedding-v3.npz")["v"]
    Q = np.load(C.CACHE_DIR / "emb_probe_queries_200_text-embedding-v3.npz")["v"]
    V = V / (np.linalg.norm(V, axis=1)[:, None] + 1e-9)
    Q = Q / (np.linalg.norm(Q, axis=1)[:, None] + 1e-9)
    return V, Q


def best_window(body: str, qset: set[str], width: int, step: int = 50) -> str:
    """按 query 实词覆盖率找覆盖最高的 width 字窗口。"""
    if len(body) <= width:
        return body
    best, best_s = 0, -1.0
    for s in range(0, max(1, len(body) - width) + 1, step):
        seg = body[s : s + width]
        t = _qtokens(seg)
        if not t:
            continue
        sc = len(t & qset) / len(qset)
        if sc > best_s:
            best_s, best = sc, s
    return body[best : best + width]


def eval_mode(leaves, sims, qs, mode: str, budget: int = 3000, width: int = 600,
              qidx: set[int] | None = None):
    aids = [c.article_id for c in leaves]
    total, n = 0.0, 0
    for j, q in enumerate(qs):
        if qidx is not None and j not in qidx:
            continue
        ans = (q.get("answer") or "").strip()
        gold = set(q["article_ids"])
        if not ans or not gold:
            continue
        qset = _qtokens(q["question"]) | _qtokens(ans)
        order = sims[:, j].argsort()[::-1]
        parts, used = [], 0
        for i in order[:2000]:
            if aids[i] not in gold:
                continue
            body = leaves[i].body
            if mode == "whole":
                t = body
            elif mode == "head1000":
                t = body[:1000]
            else:
                t = best_window(body, qset, width)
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


def long_questions(leaves, sims, qs, thr: int = 2000) -> set[int]:
    """命中父节（按整节口径取满预算）总长 > thr 的题，用于长节专项对比。"""
    aids = [c.article_id for c in leaves]
    out: set[int] = set()
    for j, q in enumerate(qs):
        gold = set(q["article_ids"])
        if not gold:
            continue
        used, seen = 0, set()
        for i in sims[:, j].argsort()[::-1][:2000]:
            if aids[i] not in gold or aids[i] in seen:
                continue
            seen.add(aids[i])
            used += len(leaves[i].body)
        if used > thr:
            out.add(j)
    return out


def main() -> None:
    kb = load_kb_raw()
    qs = load_qa("expertwritten")
    leaves = build_leaves(kb, "h2")
    V, Q = load_vecs()
    sims = V @ Q.T
    print(f"块 {len(leaves)} | 题 {len(qs)}")
    print(f"{'喂法':<26}{'可见率':>8}{'平均字/篇':>10}")
    for name, mode, w in (
        ("整节回填（父块全文）", "whole", 0),
        ("窗口 600 字", "win", 600),
        ("窗口 1000 字", "win", 1000),
        ("块前 1000 字（现行）", "head1000", 0),
    ):
        v, n = eval_mode(leaves, sims, qs, mode, width=w)
        avg = np.mean(
            [len(leaves[i].body) if mode == "whole" else (w if mode == "win" else 1000)
             for i in range(min(200, len(leaves)))]
        )
        print(f"{name:<26}{v:>8.3f}{avg:>10.0f}")

    # 只统计「命中的节很长」的题：父块回填的主要风险区
    LQ = long_questions(leaves, sims, qs, 2000)
    print(f"\n仅长节题（父节总长 > 2000 字，n={len(LQ)}）：")
    print(f"{'喂法':<26}{'可见率':>8}")
    for name, mode, w in (
        ("整节回填（父块全文）", "whole", 0),
        ("窗口 600 字", "win", 600),
        ("窗口 1000 字", "win", 1000),
        ("块前 1000 字（现行）", "head1000", 0),
    ):
        v, n = eval_mode(leaves, sims, qs, mode, width=w, qidx=LQ)
        print(f"{name:<26}{v:>8.3f}")


if __name__ == "__main__":
    main()
