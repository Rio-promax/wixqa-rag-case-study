"""审核 runs/17_subagent_terms/terms.jsonl：独立复算，不采信提交方自检。

用法：
    python src/review_subagent_terms.py [--terms <path>]

产出：
    runs/17_subagent_terms/REVIEW.json   逐题明细 + 汇总
    runs/17_subagent_terms/REVIEW.md     人读的审核报告

口径与 16 轮 e4 完全一致：
    dense   = emb_ca1_250（块级 cosine，article_ranks 去重取首个命中）
    bm25    = 整篇 + tokenize_split，k1=1.5 b=0.75
    全命中  = gold <= top10
    RRF     = k=60, depth=100
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import exp_paper3 as P  # noqa: E402
from bm25_index import ArticleBM25, load_kb  # noqa: E402

CACHE = ROOT / "data" / "cache"
RAW = ROOT / "data" / "raw"
OUT = ROOT / "runs" / "17_subagent_terms"
DS_TERMS = CACHE / "exp_terms_deepseek_v41.jsonl"


def norm_expanded(rec: dict) -> str:
    """补词 + 原句。缺 expanded 就自己拼；返回去掉首尾空白的结果。"""
    q = (rec.get("question") or "").strip()
    if rec.get("expanded"):
        return rec["expanded"].strip()
    terms = rec.get("terms") or []
    if isinstance(terms, str):
        terms = [t.strip() for t in terms.split(",") if t.strip()]
    return (" ".join(terms) + " " + q).strip()


def term_tokens(terms: list[str]) -> list[list[str]]:
    out = []
    for t in terms:
        if not isinstance(t, str):
            continue
        toks = P.tokenize_split(t)
        if toks:
            out.append(toks)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--terms", default=str(OUT / "terms.jsonl"))
    ap.add_argument("--sample", type=int, default=10)
    ap.add_argument("--out", default=str(OUT), help="输出目录")
    args = ap.parse_args()
    tp = Path(args.terms)
    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)

    # ---------- 1. 数据完整性 ----------
    rows = P.read_jsonl(tp)
    qs = P.read_jsonl(RAW / "wixqa_expertwritten.jsonl")
    for i, q in enumerate(qs):
        q["qid"] = f"expertwritten-{i:04d}"
    byq = {q["qid"]: q for q in qs}
    ids_kb, texts = load_kb()
    title = {str(r["id"]): (r.get("title") or r["contents"][:60]) for r in P.read_jsonl(RAW / "wix_kb_corpus.jsonl")}

    checks = {"rows": len(rows), "unique_qid": len({r.get("qid") for r in rows}), "problems": []}
    seen: set[str] = set()
    dup = []
    for r in rows:
        qid = r.get("qid")
        if qid in seen:
            dup.append(qid)
        seen.add(qid)
    missing = [q["qid"] for q in qs if q["qid"] not in seen]
    extra = [q for q in seen if q not in byq]
    bad_expanded = []
    empty_terms = []
    for r in rows:
        qid = r.get("qid")
        if qid not in byq:
            continue
        exp = norm_expanded(r)
        if byq[qid]["question"].strip() not in exp:
            bad_expanded.append(qid)
        if not (r.get("terms") or []):
            empty_terms.append(qid)
    checks.update(
        {
            "dup": len(dup),
            "missing": len(missing),
            "extra": len(extra),
            "expanded_not_containing_question": len(bad_expanded),
            "empty_terms": len(empty_terms),
        }
    )
    checks["problems"] = [
        f"缺 {len(missing)} 题: {missing[:5]}",
        f"重复 {len(dup)} 条: {dup[:5]}",
        f"多余 {len(extra)} 条: {extra[:5]}",
        f"expanded 未含原句: {bad_expanded[:5]}",
        f"terms 为空: {empty_terms[:5]}",
    ]
    checks["problems"] = [p for p in checks["problems"] if not p.startswith(("缺 0", "重复 0", "多余 0", "expanded 未含原句: []", "terms 为空: []"))]

    # ---------- 2. 词级质量 ----------
    bm = ArticleBM25.load(CACHE / "bm25_article_split")
    vocab = set(bm.post.keys())
    ids_bm = list(bm.ids)
    df = {t: len(bm.post[t][0]) for t in bm.post}
    N = bm.N

    all_terms = []
    oov_terms = 0
    tok_total = 0
    tok_oov = 0
    generic_terms = 0
    idfs = []
    per_q_terms = {}
    for r in rows:
        terms = r.get("terms") or []
        if isinstance(terms, str):
            terms = [t.strip() for t in terms.split(",") if t.strip()]
        terms = [t for t in terms if isinstance(t, str) and t.strip()]
        per_q_terms[r["qid"]] = terms
        all_terms.extend(terms)
        for toks in term_tokens(terms):
            tok_total += len(toks)
            hit = [t for t in toks if t in vocab]
            tok_oov += len(toks) - len(hit)
            if not hit:
                oov_terms += 1
                continue
            mean_idf = sum(bm.idf(t) for t in hit) / len(hit)
            idfs.append(mean_idf)
            max_df = max(df.get(t, 0) for t in hit)
            if mean_idf < 3.0 or max_df / N > 0.05:
                generic_terms += 1

    uniq = Counter(t.lower() for t in all_terms)
    term_stats = {
        "terms_total": len(all_terms),
        "terms_unique": len(uniq),
        "terms_per_q_median": float(np.median([len(v) for v in per_q_terms.values()])) if per_q_terms else 0,
        "terms_per_q_min": min((len(v) for v in per_q_terms.values()), default=0),
        "terms_per_q_max": max((len(v) for v in per_q_terms.values()), default=0),
        "term_oov_rate": oov_terms / max(1, len(idfs) + oov_terms),
        "token_oov_rate": tok_oov / max(1, tok_total),
        "generic_rate": generic_terms / max(1, len(idfs)),
        "idf_mean": float(np.mean(idfs)) if idfs else 0.0,
        "idf_p50": float(np.median(idfs)) if idfs else 0.0,
        "top_repeated": uniq.most_common(15),
    }

    # ---------- 3. 效果复算（同口径四臂） ----------
    ds = {r["qid"]: norm_expanded(r) for r in P.read_jsonl(DS_TERMS)}
    sub = {r["qid"]: norm_expanded(r) for r in rows if r.get("qid") in byq}

    ca1 = P.read_jsonl(CACHE / "chunks_ca1_250.jsonl")
    ids1 = [c["article_id"] for c in ca1]
    V = P.load_vec(CACHE / "emb_ca1_250")
    qvec = {r["q"]: np.asarray(r["v"], dtype="float32") for r in P.read_jsonl(CACHE / "qvec_bge_m3.jsonl")}

    arms = ["dense_orig", "bm25_orig", "bm25_ds", "bm25_sub", "rrf_asym_ds", "rrf_asym_sub", "rrf_sub_w15"]
    hits = {a: {"all": 0, "any": 0} for a in arms}
    detail = []
    for q in qs:
        qid = q["qid"]
        gold = set(q["article_ids"])
        qo = qvec[q["question"]]
        qo = qo / (np.linalg.norm(qo) or 1e-9)
        d_o = P.article_ranks(V @ qo, ids1)
        b_o = P.article_ranks(bm.scores(q["question"]), ids_bm)
        b_ds = P.article_ranks(bm.scores(ds[qid]), ids_bm) if qid in ds else b_o
        b_sub = P.article_ranks(bm.scores(sub[qid]), ids_bm) if qid in sub else b_o

        sel = {
            "dense_orig": set(d_o[:10]),
            "bm25_orig": set(b_o[:10]),
            "bm25_ds": set(b_ds[:10]),
            "bm25_sub": set(b_sub[:10]),
            "rrf_asym_ds": set(P.rrf_merge([d_o, b_ds], [1.0, 1.0])[:10]),
            "rrf_asym_sub": set(P.rrf_merge([d_o, b_sub], [1.0, 1.0])[:10]),
            "rrf_sub_w15": set(P.rrf_merge([d_o, b_sub], [1.5, 1.0])[:10]),
        }
        row = {"qid": qid, "n_gold": len(gold), "question": q["question"]}
        for a, s in sel.items():
            ok = gold <= s
            hits[a]["all"] += ok
            hits[a]["any"] += bool(gold & s)
            row[a] = ok
        row["gold_rank_bm25_sub"] = {a: (b_sub.index(a) + 1 if a in b_sub else None) for a in gold}
        row["gold_rank_bm25_ds"] = {a: (b_ds.index(a) + 1 if a in b_ds else None) for a in gold}
        detail.append(row)

    n = len(qs)
    summary = {a: {"all_hit": round(v["all"] / n, 4), "any_hit": round(v["any"] / n, 4), "all_n": v["all"]} for a, v in hits.items()}

    flip = {
        "sub_vs_ds_bm25": {
            "gain": [r["qid"] for r in detail if not r["bm25_ds"] and r["bm25_sub"]],
            "loss": [r["qid"] for r in detail if r["bm25_ds"] and not r["bm25_sub"]],
        },
        "sub_vs_ds_rrf": {
            "gain": [r["qid"] for r in detail if not r["rrf_asym_ds"] and r["rrf_asym_sub"]],
            "loss": [r["qid"] for r in detail if r["rrf_asym_ds"] and not r["rrf_asym_sub"]],
        },
        "sub_vs_dense_rrf": {
            "gain": [r["qid"] for r in detail if not r["dense_orig"] and r["rrf_asym_sub"]],
            "loss": [r["qid"] for r in detail if r["dense_orig"] and not r["rrf_asym_sub"]],
        },
    }

    # ---------- 4. 逐题名次改善：补词把金标推进了多少 ----------
    rank_move = []
    for r in detail:
        moves = []
        for a, r_ds in r["gold_rank_bm25_ds"].items():
            r_sub = r["gold_rank_bm25_sub"].get(a)
            moves.append((a, r_ds, r_sub))
        rank_move.append({"qid": r["qid"], "moves": moves})
    improved = sum(1 for x in rank_move if any(s is not None and d is not None and s < d for _, d, s in x["moves"]))
    worsened = sum(1 for x in rank_move if any(s is not None and d is not None and s > d for _, d, s in x["moves"]))

    # ---------- 5. 抽样 ----------
    rng = np.random.default_rng(20261124)
    pool = [r for r in detail if r["n_gold"] == 1]
    pool2 = [r for r in detail if r["n_gold"] > 1]
    pick = list(rng.choice(pool, size=min(args.sample - 2, len(pool)), replace=False)) if pool else []
    pick += list(rng.choice(pool2, size=min(2, len(pool2)), replace=False)) if pool2 else []
    sample = []
    for r in pick:
        qid = r["qid"]
        q = byq[qid]
        sample.append(
            {
                "qid": qid,
                "question": q["question"],
                "terms": per_q_terms.get(qid, []),
                "gold": [(a, title.get(str(a), "?")) for a in q["article_ids"]],
                "top10_bm25_sub": [title.get(a, a) for a in P.article_ranks(bm.scores(sub.get(qid, q["question"])), ids_bm)[:10]],
                "bm25_ds": r["bm25_ds"],
                "bm25_sub": r["bm25_sub"],
                "rrf_asym_sub": r["rrf_asym_sub"],
            }
        )

    out = {
        "meta": {"terms_file": str(tp), "n_questions": n, "vocab_size": len(vocab)},
        "integrity": checks,
        "term_stats": term_stats,
        "summary": summary,
        "flip": flip,
        "rank_move": {"improved": improved, "worsened": worsened, "total": n},
        "detail": detail,
        "sample": sample,
    }
    (outdir / "REVIEW.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------- 6. Markdown ----------
    L = []
    L.append("# 17 轮审核：独立补词方案\n")
    L.append(f"- 送审文件：`{tp}`")
    L.append(f"- 题目数：{n}｜索引词表：{len(vocab):,}\n")
    L.append("## 一、数据完整性\n")
    L.append("| 检查 | 结果 |")
    L.append("|---|---|")
    for k in ("rows", "unique_qid", "dup", "missing", "extra", "expanded_not_containing_question", "empty_terms"):
        L.append(f"| {k} | {checks[k]} |")
    L.append("")
    L.append("## 二、词级质量\n")
    t = term_stats
    L.append("| 指标 | 值 | 含义 |")
    L.append("|---|---:|---|")
    L.append(f"| 词总数 / 去重 | {t['terms_total']} / {t['terms_unique']} | |")
    L.append(f"| 每题词数 min/中位/max | {t['terms_per_q_min']} / {t['terms_per_q_median']:.0f} / {t['terms_per_q_max']} | |")
    L.append(f"| term 编造率 | {t['term_oov_rate']:.3f} | 一个 term 的所有 token 都不在索引词表 |")
    L.append(f"| token 编造率 | {t['token_oov_rate']:.3f} | 更严格 |")
    L.append(f"| 泛词率 | {t['generic_rate']:.3f} | 平均 IDF<3 或某 token 出现在 >5% 的文章 |")
    L.append(f"| 平均 IDF / 中位 IDF | {t['idf_mean']:.2f} / {t['idf_p50']:.2f} | 越高越有区分度 |")
    L.append("")
    L.append(f"高频重复词（前 15）：{', '.join(f'{w}×{c}' for w, c in t['top_repeated'])}\n")
    L.append("## 三、效果复算（同口径，k=10）\n")
    L.append("| 臂 | 全命中 | 任中 |")
    L.append("|---|---:|---:|")
    for a in arms:
        L.append(f"| {a} | {summary[a]['all_hit']:.3f} | {summary[a]['any_hit']:.3f} |")
    L.append("")
    L.append("## 四、与既有 DeepSeek 方案对照\n")
    for k, v in flip.items():
        L.append(f"- **{k}**：涨 {len(v['gain'])} / 跌 {len(v['loss'])}　涨={v['gain'][:8]}　跌={v['loss'][:8]}")
    L.append(f"\n金标 BM25 名次：改善 {improved} 题 / 变差 {worsened} 题 / 共 {n} 题。\n")
    L.append("## 五、抽样\n")
    for s in sample:
        L.append(f"### {s['qid']}")
        L.append(f"- 问：{s['question']}")
        L.append(f"- 补词：`{', '.join(s['terms'])}`")
        L.append(f"- 金标：{'; '.join(f'{a} {t}' for a, t in s['gold'])}")
        L.append(f"- BM25 sub top10：{'; '.join(s['top10_bm25_sub'][:5])}")
        L.append(f"- 命中：ds={s['bm25_ds']} sub={s['bm25_sub']} rrf={s['rrf_asym_sub']}\n")
    (outdir / "REVIEW.md").write_text("\n".join(L), encoding="utf-8")
    print("written REVIEW.json / REVIEW.md", flush=True)


if __name__ == "__main__":
    main()
