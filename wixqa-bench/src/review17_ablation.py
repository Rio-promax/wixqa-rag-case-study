"""17 轮深度审核：显著性、消融、归因。

用法：python src/review17_ablation.py

回答四个问题：
1. 新方案比旧方案好的 2.5pp，是信号还是噪音？（McNemar + bootstrap）
2. 涨的是哪一类题？（单文档 / 多文档）
3. 它声称的机制（标题式短语 → 重复 token 隐式加权）真的在起作用吗？（去重消融）
4. 它给出的标题，有多少是逐字复现金标标题？（记忆嫌疑）
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import exp_paper3 as P  # noqa: E402
from bm25_index import ArticleBM25, load_kb  # noqa: E402

CACHE = ROOT / "data" / "cache"
RAW = ROOT / "data" / "raw"
OUT = ROOT / "runs" / "17_subagent_terms"
SUB = OUT / "terms.jsonl"
DS = CACHE / "exp_terms_deepseek_v41.jsonl"


def mcnemar_exact(b: int, c: int) -> float:
    """配对二项精确检验（双侧）。b/c 是两方案各自的胜场。"""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(0, k + 1)) / 2**n
    return min(1.0, 2 * p)


def boot_ci(diff: np.ndarray, n_boot: int = 5000, seed: int = 7) -> tuple[float, float]:
    """按题重采样，diff 是每题的 0/1 差值（新-旧）。"""
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(diff), size=(n_boot, len(diff)))
    means = diff[idx].mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def dedup_tokens_expanded(terms: list[str], question: str) -> str:
    """把 terms 的 token 去重后再拼，破坏"多短语重复命中同一 token"的隐式加权。"""
    seen: set[str] = set()
    keep: list[str] = []
    for t in terms:
        toks = P.tokenize_split(t)
        new = [x for x in toks if x not in seen]
        if not new:
            continue
        seen.update(new)
        keep.append(" ".join(new))
    return (" ".join(keep) + " " + question).strip()


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def main() -> None:
    qs = P.read_jsonl(RAW / "wixqa_expertwritten.jsonl")
    for i, q in enumerate(qs):
        q["qid"] = f"expertwritten-{i:04d}"
    sub_rows = {r["qid"]: r for r in P.read_jsonl(SUB)}
    ds_rows = {r["qid"]: r for r in P.read_jsonl(DS)}
    title = {}
    for r in P.read_jsonl(RAW / "wix_kb_corpus.jsonl"):
        title[str(r["id"])] = r.get("title") or ""

    ids_kb, texts = load_kb()
    bm = ArticleBM25.load(CACHE / "bm25_article_split")
    ids_bm = list(bm.ids)
    ca1 = P.read_jsonl(CACHE / "chunks_ca1_250.jsonl")
    ids1 = [c["article_id"] for c in ca1]
    V = P.load_vec(CACHE / "emb_ca1_250")
    qvec = {r["q"]: np.asarray(r["v"], dtype="float32") for r in P.read_jsonl(CACHE / "qvec_bge_m3.jsonl")}

    # ---------- 标题复现率（记忆嫌疑） ----------
    title_hits = []
    for q in qs:
        qid = q["qid"]
        terms = sub_rows.get(qid, {}).get("terms") or []
        gold_titles = [title.get(str(a), "") for a in q["article_ids"]]
        gold_toks = [set(P.tokenize_split(t)) for t in gold_titles if t]
        best = 0.0
        best_pair = None
        for t in terms:
            tt = set(P.tokenize_split(t))
            for gt in gold_toks:
                j = jaccard(tt, gt)
                if j > best:
                    best, best_pair = j, (t, gold_titles[gold_toks.index(gt)])
        title_hits.append({"qid": qid, "best_jaccard": best, "pair": best_pair, "n_gold": len(gold_titles)})
    exact = sum(1 for x in title_hits if x["best_jaccard"] >= 0.95)
    near = sum(1 for x in title_hits if 0.6 <= x["best_jaccard"] < 0.95)
    low = sum(1 for x in title_hits if x["best_jaccard"] < 0.3)

    # ---------- 构造消融臂 ----------
    variants = {}
    for q in qs:
        qid = q["qid"]
        rec = sub_rows.get(qid, {})
        terms = rec.get("terms") or []
        qtext = q["question"]
        variants[qid] = {
            "sub_full": rec.get("expanded") or (" ".join(terms) + " " + qtext),
            "sub_dedup": dedup_tokens_expanded(terms, qtext),
            "sub_title_only": ((" ".join(terms[:1]) + " " + qtext).strip() if terms else qtext),
            "sub_first3": ((" ".join(terms[:3]) + " " + qtext).strip() if terms else qtext),
            "sub_no_brand": (
                (" ".join([t for t in terms if "wix" not in t.lower()]) + " " + qtext).strip() if terms else qtext
            ),
            "ds_full": ds_rows[qid]["expanded"] if qid in ds_rows else qtext,
        }

    arms = list(next(iter(variants.values())).keys())
    hits = {a: {"all": 0, "any": 0} for a in arms}
    hits["dense"] = {"all": 0, "any": 0}
    per_q = []
    for q in qs:
        qid = q["qid"]
        gold = set(q["article_ids"])
        qo = qvec[q["question"]]
        qo = qo / (np.linalg.norm(qo) or 1e-9)
        d_o = P.article_ranks(V @ qo, ids1)
        row = {"qid": qid, "n_gold": len(gold)}
        dsel = set(d_o[:10])
        hits["dense"]["all"] += gold <= dsel
        hits["dense"]["any"] += bool(gold & dsel)
        row["dense"] = gold <= dsel
        for a in arms:
            b = P.article_ranks(bm.scores(variants[qid][a]), ids_bm)
            sel = set(b[:10])
            ok = gold <= sel
            hits[a]["all"] += ok
            hits[a]["any"] += bool(gold & sel)
            row[a] = ok
            if a in ("sub_full", "ds_full"):
                row[f"{a}_rrf"] = gold <= set(P.rrf_merge([d_o, b], [1.0, 1.0])[:10])
        per_q.append(row)

    n = len(qs)
    summary = {a: {"all_hit": round(v["all"] / n, 4), "any_hit": round(v["any"] / n, 4), "n": v["all"]} for a, v in hits.items()}

    # RRF 层
    rrf_hits = {"sub_full_rrf": 0, "ds_full_rrf": 0}
    for r in per_q:
        for k in rrf_hits:
            rrf_hits[k] += bool(r.get(k))
    summary["sub_full_rrf"] = {"all_hit": round(rrf_hits["sub_full_rrf"] / n, 4), "n": rrf_hits["sub_full_rrf"]}
    summary["ds_full_rrf"] = {"all_hit": round(rrf_hits["ds_full_rrf"] / n, 4), "n": rrf_hits["ds_full_rrf"]}

    # ---------- 显著性 ----------
    sig = {}
    for new, old in (("sub_full", "ds_full"), ("sub_full_rrf", "ds_full_rrf"), ("sub_full", "dense")):
        diff = np.array([int(bool(r.get(new))) - int(bool(r.get(old))) for r in per_q], dtype=float)
        b = int((diff > 0).sum())
        c = int((diff < 0).sum())
        lo, hi = boot_ci(diff)
        sig[f"{new}_vs_{old}"] = {
            "delta_pp": round(100 * diff.mean(), 2),
            "gain": b,
            "loss": c,
            "mcnemar_p": round(mcnemar_exact(b, c), 4),
            "boot95": [round(100 * lo, 2), round(100 * hi, 2)],
            "significant": bool(mcnemar_exact(b, c) < 0.05),
        }

    # ---------- 分层 ----------
    strata = {}
    for label, pred in (("single", lambda r: r["n_gold"] == 1), ("multi", lambda r: r["n_gold"] > 1)):
        idx = [r for r in per_q if pred(r)]
        if not idx:
            continue
        strata[label] = {
            "n": len(idx),
            "dense": round(sum(r["dense"] for r in idx) / len(idx), 3),
            "bm25_sub": round(sum(r["sub_full"] for r in idx) / len(idx), 3),
            "bm25_ds": round(sum(r["ds_full"] for r in idx) / len(idx), 3),
            "rrf_sub": round(sum(bool(r.get("sub_full_rrf")) for r in idx) / len(idx), 3),
            "rrf_ds": round(sum(bool(r.get("ds_full_rrf")) for r in idx) / len(idx), 3),
        }

    out = {
        "summary": summary,
        "significance": sig,
        "strata": strata,
        "title_reproduction": {
            "exact_ge_0.95": exact,
            "near_0.6_0.95": near,
            "low_lt_0.3": low,
            "examples": [x for x in title_hits if x["best_jaccard"] >= 0.6][:8],
        },
        "terms_per_q": {k: float(np.mean([len(sub_rows[q["qid"]].get("terms") or []) for q in qs]))},
    }
    (OUT / "ABLATION.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    L = []
    L.append("# 17 轮深度审核：显著性、消融、归因\n")
    L.append("## 一、各臂全命中（k=10）\n")
    L.append("| 臂 | 全命中 | 题数 | 说明 |")
    L.append("|---|---:|---:|---|")
    desc = {
        "dense": "纯向量，原句",
        "ds_full": "旧方案（DS）+ 原句，BM25",
        "sub_full": "新方案 + 原句，BM25",
        "sub_dedup": "新方案，token 去重后（破坏隐式加权）",
        "sub_title_only": "只保留第一条（标题式短语）+ 原句",
        "sub_first3": "前三条 + 原句",
        "sub_no_brand": "去掉含 wix 的 term + 原句",
        "sub_full_rrf": "新方案 + 向量原句 RRF 1:1",
        "ds_full_rrf": "旧方案 + 向量原句 RRF 1:1",
    }
    for a in ["dense", "ds_full", "sub_full", "sub_dedup", "sub_title_only", "sub_first3", "sub_no_brand", "ds_full_rrf", "sub_full_rrf"]:
        L.append(f"| {a} | {summary[a]['all_hit']:.3f} | {summary[a]['n']} | {desc.get(a,'')} |")
    L.append("")
    L.append("## 二、显著性（配对，n=200）\n")
    L.append("| 对比 | Δ(pp) | 涨/跌 | McNemar p | bootstrap 95% CI | 显著 |")
    L.append("|---|---:|---|---:|---|---|")
    for k, v in sig.items():
        L.append(
            f"| {k} | {v['delta_pp']:+.2f} | {v['gain']}/{v['loss']} | {v['mcnemar_p']:.3f} | "
            f"[{v['boot95'][0]:+.2f}, {v['boot95'][1]:+.2f}] | {'是' if v['significant'] else '否'} |"
        )
    L.append("")
    L.append("## 三、分层\n")
    L.append("| 子集 | n | dense | BM25 旧 | BM25 新 | RRF 旧 | RRF 新 |")
    L.append("|---|---:|---:|---:|---:|---:|---:|")
    for k, v in strata.items():
        L.append(f"| {k} | {v['n']} | {v['dense']:.3f} | {v['bm25_ds']:.3f} | {v['bm25_sub']:.3f} | {v['rrf_ds']:.3f} | {v['rrf_sub']:.3f} |")
    L.append("")
    L.append("## 四、标题复现率（记忆嫌疑）\n")
    tr = out["title_reproduction"]
    L.append(f"- 与某个金标标题 Jaccard ≥ 0.95（几乎逐字）：**{tr['exact_ge_0.95']} / 200**")
    L.append(f"- 0.6 ≤ Jaccard < 0.95（大致复现）：**{tr['near_0.6_0.95']} / 200**")
    L.append(f"- Jaccard < 0.3（完全不同）：**{tr['low_lt_0.3']} / 200**\n")
    L.append("示例：")
    for e in tr["examples"]:
        L.append(f"- `{e['qid']}` J={e['best_jaccard']:.2f}：补 `{e['pair'][0]}` ／ 金标标题 `{e['pair'][1]}`")
    (OUT / "ABLATION.md").write_text("\n".join(L), encoding="utf-8")
    print("written ABLATION.json / ABLATION.md", flush=True)
    for a in ["dense", "ds_full", "sub_full", "sub_dedup", "sub_title_only", "sub_first3", "sub_no_brand", "ds_full_rrf", "sub_full_rrf"]:
        print(f"{a:18s} {summary[a]['all_hit']:.3f}")
    for k, v in sig.items():
        print(f"{k:28s} {v['delta_pp']:+.2f}pp gain={v['gain']} loss={v['loss']} p={v['mcnemar_p']:.3f}")


if __name__ == "__main__":
    main()
