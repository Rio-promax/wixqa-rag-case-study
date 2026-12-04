"""R40：只读重建两批 v4.4 原问检索排序，供基线核验与后续 A/B 使用。

不调用任何付费 API：只复用 qvec_bge_m3 / emb_* 缓存、冻结 BM25 索引与既有 rerank 分数缓存。
产物写入 runs/40_l0_query_split/，不覆盖任何旧缓存或 run。
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402

import build_v4_ctx as v4  # noqa: E402
from build_ab_v3_ctx import ChunkBM25  # noqa: E402

# bm25_article_split.pkl 当初由 `python src/bm25_index.py` 直接保存，类路径是 __main__。
# 只读加载时把同一个类挂回 __main__，不改索引文件本身。
import bm25_index as _bm25_mod  # noqa: E402

sys.modules["__main__"].ArticleBM25 = _bm25_mod.ArticleBM25

OUT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache"


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.open(encoding="utf-8") if l.strip()]


def load_qids(p: Path) -> list[str]:
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        out.append(json.loads(s)["qid"] if s.startswith("{") else s)
    return out


def load_rerank(paths: list[Path]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for p in paths:
        if not p.exists():
            continue
        for r in load_jsonl(p):
            if r.get("ids") and r.get("scores"):
                out[r["qid"]] = r
    return out


def art_rank_v44(
    qid: str,
    question: str,
    cands: list[dict],
    scores: list[float],
    kb: dict,
    glossary: dict,
    art_all_map: dict[str, list[dict]],
) -> list[dict]:
    """复制 build_v4_ctx.select_top_articles_v44 的篇级打分和克隆折叠，输出全量篇级名次。"""
    by_art: dict[str, list[dict]] = defaultdict(list)
    for i, c in enumerate(cands):
        by_art[c["article_id"]].append({**c, "rerank": float(scores[i])})

    q_low = question.lower()
    q_feature = bool(v4.FEATURE_Q_RE.search(q_low))
    q_pl = v4.product_lines_in(question, glossary)
    q_editors = v4.question_editors(question)
    q_pay_competitor = (
        any(k in q_low for k in ("square", "paypal", "stripe")) and "wix payments" not in q_low
    )

    recs: list[dict] = []
    for aid, sls in by_art.items():
        sls.sort(key=lambda x: (-x["rerank"], x["slice_id"]))
        best = sls[0]
        if (
            best["rerank"] >= 0.999
            and best["h2_key"] != "__root__"
            and best.get("part_count", 1) > 1
        ):
            tied = [
                s for s in sls
                if s["h2_key"] == best["h2_key"]
                and s["rerank"] >= 0.999
                and (best["rerank"] - s["rerank"]) <= 0.0002
            ]
            if tied:
                best = min(tied, key=lambda x: (x.get("part_index", 0), x["start_seq"]))
        title = kb.get(aid, {}).get("title") or best.get("title", "")
        atype = kb.get(aid, {}).get("article_type") or best.get("article_type", "article")
        mult, pl_conflict, ed_conflict, pos_conflict = v4._art_prior_mult(
            title, atype, q_feature, q_pl, q_pay_competitor, glossary,
            q_editors=q_editors, editor_ortho=True, question=question, v44=True,
        )
        art_final = best["rerank"] * mult
        best_copy = {**best, "final": art_final}
        rep = v4._resolve_root_guard(best_copy, sls, art_all_map.get(aid, [best_copy]))
        rep["final"] = art_final
        recs.append({
            "article_id": aid,
            "title": title,
            "art_final": art_final,
            "best_rerank": best["rerank"],
            "max_rrf": max(x["rrf"] for x in sls),
            "pl_conflict": pl_conflict,
            "ed_conflict": ed_conflict,
            "pos_conflict": pos_conflict,
            "rep": rep,
            "cands": sls,
        })

    recs.sort(key=lambda x: (-x["art_final"], x["rep"]["slice_id"]))

    # 克隆折叠（与 v4.4 完全一致，仅影响可用篇集）
    if not (q_editors - {"wix_editor"}):
        by_base: dict[str, list[dict]] = defaultdict(list)
        for rec in recs:
            base, ek = v4.strip_editor_prefix(rec["title"])
            if ek is not None and base:
                by_base[base].append(rec)
        drop: set[str] = set()
        for base, grp in by_base.items():
            if len(grp) <= 1:
                continue
            grp_sorted = sorted(grp, key=lambda x: (-x["art_final"], x["rep"]["slice_id"]))
            winner = grp_sorted[0]
            wix_ed = next((x for x in grp_sorted if v4.strip_editor_prefix(x["title"])[1] == "wix_editor"), None)
            if wix_ed is not None and (winner["art_final"] - wix_ed["art_final"]) < 0.02:
                winner = wix_ed
            for x in grp_sorted:
                if x["article_id"] != winner["article_id"]:
                    drop.add(x["article_id"])
        if drop:
            recs = [r for r in recs if r["article_id"] not in drop]
    return recs


def main() -> None:
    t0 = time.time()
    kb = v4.load_kb_meta()
    doctype = v4.load_doctype()
    glossary = v4.load_glossary()
    chunks = load_jsonl(v4.V3_CHUNKS_PATH)
    slices = load_jsonl(CACHE / "v4_slices.jsonl")

    art_slices: dict[str, list[int]] = defaultdict(list)
    chunk_to_slice: dict[tuple[str, int], int] = {}
    for s in slices:
        art_slices[s["article_id"]].append(s["slice_id"])
        for seq in s["seqs"]:
            chunk_to_slice[(s["article_id"], seq)] = s["slice_id"]
    l0_to_slice = [chunk_to_slice[(c["article_id"], c["seq"])] for c in chunks]
    art_all_map = {
        aid: sorted([slices[sid] for sid in sids], key=lambda x: (x["start_seq"], x["end_seq"]))
        for aid, sids in art_slices.items()
    }

    qexp: dict[str, dict] = {}
    for p in (CACHE / "ab_v3_qexp_p60.jsonl", ROOT / "runs" / "17_subagent_terms" / "terms.jsonl"):
        for r in load_jsonl(p):
            if r.get("expanded") or r.get("terms"):
                qexp.setdefault(r["qid"], {
                    "qid": r["qid"],
                    "terms": r.get("terms") or [],
                    "expanded": r.get("expanded") or "",
                })
    terms16 = v4.load_terms16()

    print("[load] embeddings ...", flush=True)
    V0 = v4.build_or_load_embeddings([c["text"] for c in chunks], CACHE / "emb_v3_A_l0", "", "", 32, 16)
    Vs = v4.build_or_load_embeddings([s["text"] for s in slices], CACHE / "emb_v4_slice", "", "", 32, 16)
    skel_ids, skel_texts = v4.build_skeletons(list(art_slices), chunks, kb)
    Vk = v4.build_or_load_embeddings(skel_texts, CACHE / "emb_v4_skel", "", "", 32, 16)
    bm_article = v4.ArticleBM25.load()
    bm_slice = ChunkBM25([s["text"] for s in slices])

    qvec_cache: dict[str, np.ndarray] = {}
    for r in load_jsonl(CACHE / "qvec_bge_m3.jsonl"):
        v = np.asarray(r["v"], dtype="float32")
        qvec_cache[r["q"]] = v / (np.linalg.norm(v) or 1e-9)

    ew = load_jsonl(ROOT / "data" / "raw" / "wixqa_expertwritten.jsonl")
    by_qid = {
        f"expertwritten-{i:04d}": {**row, "qid": f"expertwritten-{i:04d}"}
        for i, row in enumerate(ew)
    }

    batches = {
        "p60": {
            "qids": load_qids(ROOT / "runs" / "index" / "probe60.jsonl"),
            "run": ROOT / "runs" / "32_v4_4_p60" / "v4_4_deep_mt1500_sol.jsonl",
            "ctx": CACHE / "ctx_v4_4_p60.jsonl",
            "rerank": [CACHE / "rerank_v4_p60.jsonl", CACHE / "rerank_v4_1_p60.jsonl"],
        },
        "p60v2": {
            "qids": load_qids(ROOT / "runs" / "index" / "probe60_v2.jsonl"),
            "run": ROOT / "runs" / "38_p60v2_ab" / "armA_v4_4_deepv2.jsonl",
            "ctx": CACHE / "ctx_v4_4_p60v2.jsonl",
            "rerank": [CACHE / "rerank_v4_4_p60v2.jsonl"],
        },
    }

    result: dict = {"config": {
        "chunks": v4.V3_CHUNKS_PATH.name,
        "slices": "v4_slices.jsonl",
        "budget": 13000,
        "v44": True,
        "api_calls": 0,
        "note": "只读复用 qvec/emb/rerank 缓存；未调用向量、重排或大模型接口",
    }, "batches": {}}

    for tag, spec in batches.items():
        qids = spec["qids"]
        rr = {r["qid"]: r for r in load_jsonl(spec["run"])}
        cx = {r["qid"]: r for r in load_jsonl(spec["ctx"])}
        rk = load_rerank(spec["rerank"])
        print(f"\n[{tag}] rerank cache {len(rk)} qids", flush=True)
        batch_out = []
        mismatch_ids = []
        for n, qid in enumerate(qids, 1):
            q = by_qid[qid]
            ge = v4.qexp_with_guard(
                qid, q["question"], qexp[qid]["terms"], qexp[qid]["expanded"], terms16, glossary
            )
            cands, pool_diag = v4.choose_candidates(
                qvec_cache[q["question"]], V0, Vs, Vk, l0_to_slice,
                slices, art_slices, skel_ids, bm_article, bm_slice, ge["expanded"],
            )
            ids = [c["slice_id"] for c in cands]
            cached = rk.get(qid)
            if not cached:
                raise SystemExit(f"missing rerank cache for {qid}")
            if cached["ids"] != ids:
                mismatch_ids.append(qid)
                # 用缓存的 ids 顺序对齐分数；候选对象仍取本地重建结果
                by_id = {c["slice_id"]: c for c in cands}
                cands = [by_id[i] for i in cached["ids"]]
                ids = cached["ids"]
            scores = cached["scores"]

            recs = art_rank_v44(qid, q["question"], cands, scores, kb, glossary, art_all_map)
            picked, _ = v4.select_top_articles_v44(
                qid, q["question"], cands, scores, kb, glossary, art_all_map, max_docs=10
            )
            top10 = [r["article_id"] for r in picked]
            ctx_ids = [x["article_id"] for x in cx[qid]["items"]]
            run_ids = rr[qid]["retrieved_article_ids"]
            gold = list(rr[qid]["gold_article_ids"])
            art_rank = {r["article_id"]: i + 1 for i, r in enumerate(recs)}
            batch_out.append({
                "qid": qid,
                "question": q["question"],
                "gold": gold,
                "top10": top10,
                "ctx_ids": ctx_ids,
                "run_ids": run_ids,
                "match_ctx": top10 == ctx_ids,
                "match_run": top10 == run_ids,
                "art_rank": art_rank,
                "art_final": {r["article_id"]: round(r["art_final"], 6) for r in recs},
                "rerank_score": {r["article_id"]: round(r["best_rerank"], 6) for r in recs},
                "pool_size": len(cands),
                "pool_articles": sorted({c["article_id"] for c in cands}),
            })
            if n % 20 == 0:
                print(f"  [rebuild] {n}/{len(qids)}", flush=True)
        bad_ctx = [x["qid"] for x in batch_out if not x["match_ctx"]]
        bad_run = [x["qid"] for x in batch_out if not x["match_run"]]
        full = sum(1 for x in batch_out if set(x["gold"]) <= set(x["top10"]))
        zero = sum(1 for x in batch_out if not (set(x["gold"]) & set(x["top10"])))
        partial = len(batch_out) - full - zero
        print(f"[{tag}] mismatch candidate ids={len(mismatch_ids)} {mismatch_ids[:5]}")
        print(f"[{tag}] top10 != ctx: {len(bad_ctx)} {bad_ctx[:5]}")
        print(f"[{tag}] top10 != run: {len(bad_run)} {bad_run[:5]}")
        print(f"[{tag}] full={full} partial={partial} zero={zero}")
        batch_out_summary = {
            "qids": qids,
            "mismatch_candidate_ids": mismatch_ids,
            "top10_ctx_mismatch": bad_ctx,
            "top10_run_mismatch": bad_run,
            "counts": {"full": full, "partial": partial, "zero": zero, "n": len(batch_out)},
            "questions": batch_out,
        }
        batch_data_path = OUT / f"baseline_{tag}.json"
        batch_data_path.write_text(json.dumps(batch_out_summary, ensure_ascii=False, indent=2), encoding="utf-8")
        result["batches"][tag] = batch_out_summary
        del batch_out_summary["questions"]

    (OUT / "baseline_rebuild.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\nDONE {(time.time()-t0)/60:.1f} min → {OUT}", flush=True)


if __name__ == "__main__":
    main()
