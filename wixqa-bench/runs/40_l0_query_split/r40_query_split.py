"""R40：A 原问检索 vs B 原问检索 + 条件触发子问题拆分（纯离线、0 API）。

规则在 NOTE.md 中先于本脚本结果冻结。只读复用 qvec/emb/BM25/rerank 缓存。
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(OUT))

import build_v4_ctx as v4  # noqa: E402
import bm25_index as bm25_mod  # noqa: E402
import rebuild_baseline as rb  # noqa: E402
from build_ab_v3_ctx import ChunkBM25, tokenize_split  # noqa: E402

sys.modules["__main__"].ArticleBM25 = bm25_mod.ArticleBM25
CACHE = ROOT / "data" / "cache"

# ---- 触发器（与 NOTE.md 一一对应，先于结果冻结）----
ONE_OTHER = re.compile(r"\bone\b.{0,180}\bother\b", re.I)
BOTH_AND = re.compile(r"\bboth\b.{0,180}\band\b", re.I)
LIST3 = re.compile(r",\s*([^,.!?]{2,60}?)(?:\s*,\s*)?(?:\s+and\s+)([^,.!?]{2,60})", re.I)
ACTION_WORDS = (
    r"(?:set(?:ting)? up|change|add|create|connect|upload|update|make|use|open|edit|remove|find|"
    r"check|show|display|sort|rename|restore|customize|receive|send|buy|sell|mirror|hide|filter|"
    r"accept|verify|link)"
)
TWO_ACTIONS = re.compile(
    r"\b(?:how to|set up|change|add|create|connect|update|customize|rename|restore|receive|send|"
    r"display|show|sort|hide|filter|accept|verify|check|find|edit|remove|use|make|upload|mirror|link)\b"
    r"[^.?!]{0,140}\band\b[^.?!]{0,140}\b" + ACTION_WORDS + r"\b",
    re.I,
)
STOP = {
    "the", "a", "an", "and", "or", "to", "of", "for", "in", "on", "at", "my", "i", "is", "are",
    "how", "can", "do", "does", "with", "that", "this", "it", "when", "after", "from", "have",
    "has", "be", "not", "but", "if", "im", "wix", "site", "website", "would", "like", "need",
    "help", "getting", "trying", "experiencing", "want", "know", "please", "about", "into",
}


def trigger_and_subquestions(q: str, question: str, bm_article, ctx_diag: dict) -> tuple[bool, str, list[str]]:
    """返回 (是否触发, 触发原因, 子问题列表)。只用问句与首轮检索可见信号。"""
    if ONE_OTHER.search(q):
        m = ONE_OTHER.search(q)
        om = re.search(r"\bother\b", q[m.start():], re.I)
        oi = m.start() + om.start() if om else len(q)
        return True, "T1_one_other", [q[:oi].strip(), (q[:m.start()] + " " + q[oi:]).strip()]

    if BOTH_AND.search(q):
        m = BOTH_AND.search(q)
        am = re.search(r"\band\b", q[m.start():], re.I)
        ai = m.start() + am.start() if am else len(q)
        return True, "T1_both_and", [q[:ai].strip(), (q[:m.start()] + " " + q[ai + 3:]).strip()]

    m = LIST3.search(q)
    if m:
        return True, "T1_list3", [
            (q[:m.start()] + " " + m.group(1)).strip(),
            (q[:m.start()] + " " + m.group(2)).strip(),
        ]

    m = TWO_ACTIONS.search(q)
    if m:
        am = re.search(r"\band\b", q[m.start():], re.I)
        ai = m.start() + am.start() if am else len(q)
        return True, "T1_two_actions", [q[:ai].strip(), q[ai + 3:].strip()]

    scores = [float(question.get("rerank_score", {}).get(a, 0.0)) for a in question.get("ctx_ids", [])]
    max_rerank = max(scores) if scores else 0.0
    n_docs = len(question.get("ctx_ids", []))
    weak_docs = n_docs <= 8
    weak_score = max_rerank < 0.75
    fold_floor = bool(ctx_diag.get("lexical_floor_used")) and int(ctx_diag.get("clones_folded") or 0) > 0
    if weak_docs or weak_score or fold_floor:
        reasons = []
        if weak_docs:
            reasons.append(f"T2_n_docs={n_docs}")
        if weak_score:
            reasons.append(f"T2_max_rerank={max_rerank:.3f}")
        if fold_floor:
            reasons.append("T2_fold_floor")
        toks = [t for t in tokenize_split(q) if len(t) >= 4 and t not in STOP and t in bm_article.post]
        seen, terms = set(), []
        for t in toks:
            if t not in seen:
                seen.add(t)
                terms.append(t)
        terms.sort(key=lambda t: (-bm_article.idf(t), toks.index(t)))
        terms = terms[:2]
        if not terms:
            terms = [q]
        return True, ";".join(reasons), [(t + " " + q).strip() for t in terms]

    return False, "", []


def gold_proxy_terms(gold_answer: str) -> set[str]:
    return {t for t in tokenize_split(gold_answer) if len(t) >= 4 and t not in STOP}


def proxy_coverage(terms: set[str], body: str) -> int:
    low = body.lower()
    return sum(1 for t in terms if t in low)


def moved_records(a_picked: list[dict], recs: list[dict], qid: str, q: str,
                  subqs: list[str], qexp: dict, terms16: dict, glossary: dict,
                  bm_slice: ChunkBM25, slices: list[dict]) -> tuple[list[dict], list[dict], list[dict], int]:
    """按冻结融合规则最多替换 A 的第 9/10 槽；返回 (B picked, 新增记录, 被替换记录, 池外阻断数)。"""
    if not subqs:
        return a_picked, [], [], 0, 0

    rec_by_aid = {r["article_id"]: r for r in recs}
    aid_rank = {r["article_id"]: i + 1 for i, r in enumerate(recs)}
    a_aids = {r["article_id"] for r in a_picked}
    best_rank: dict[str, tuple[int, str]] = {}
    blocked = 0
    for sq in subqs:
        ge = v4.qexp_with_guard(
            qid, sq, qexp["terms"], " ".join([*qexp["terms"], sq]), terms16, glossary
        )
        scores = v4.bm_slice_scores(bm_slice, ge["expanded"], len(slices))
        idxs = v4.topk_indices(scores, 15)
        for rank, sid in enumerate(idxs, 1):
            aid = slices[int(sid)]["article_id"]
            if aid not in rec_by_aid:
                blocked += 1
                continue
            if aid not in best_rank or (rank, sq) < best_rank[aid]:
                best_rank[aid] = (rank, sq)

    bonus_by_aid: dict[str, float] = {}
    for aid, (r, _sq) in best_rank.items():
        bonus_by_aid[aid] = 0.06 if r <= 5 else (0.03 if r <= 15 else 0.0)

    candidates = [
        r for r in recs
        if r["article_id"] not in a_aids and bonus_by_aid.get(r["article_id"], 0) > 0
    ]
    candidates.sort(
        key=lambda r: (-(r["art_final"] + bonus_by_aid[r["article_id"]]), aid_rank[r["article_id"]])
    )

    b_picked = [dict(x) for x in a_picked]
    events_added, events_dropped = [], []
    for rec in candidates[:2]:
        slots = [8, 9]
        slot = min(slots, key=lambda i: b_picked[i]["art_final"] if i < len(b_picked) else 1e9)
        if slot >= len(b_picked):
            break
        old = b_picked[slot]
        new_score = rec["art_final"] + bonus_by_aid[rec["article_id"]]
        if new_score < old["art_final"]:
            continue
        b_picked[slot] = rec
        events_added.append({
            "article_id": rec["article_id"],
            "bonus": round(bonus_by_aid[rec["article_id"]], 4),
            "subq_best_rank": best_rank[rec["article_id"]][0],
            "subq": best_rank[rec["article_id"]][1],
            "pool_rank": aid_rank[rec["article_id"]],
            "art_final": round(rec["art_final"], 6),
            "slot": slot + 1,
        })
        events_dropped.append({
            "article_id": old["article_id"],
            "pool_rank": aid_rank.get(old["article_id"]),
            "art_final": round(old["art_final"], 6),
            "slot": slot + 1,
        })

    # 只报最终净进出：同一槽被第二次替换时，第一次的候选只是中间事件。
    b_aids = {r["article_id"] for r in b_picked}
    added = [x for x in events_added if x["article_id"] in b_aids and x["article_id"] not in a_aids]
    dropped = [x for x in events_dropped if x["article_id"] in a_aids and x["article_id"] not in b_aids]
    return b_picked, added, dropped, blocked, len(events_added)


def state_of(gold: set[str], aids: set[str]) -> str:
    n = len(gold & aids)
    if n == 0:
        return "zero"
    if n < len(gold):
        return "partial"
    return "all"


def main() -> None:
    t_start = time.perf_counter()
    kb = v4.load_kb_meta()
    doctype = v4.load_doctype()
    glossary = v4.load_glossary()
    chunks = rb.load_jsonl(v4.V3_CHUNKS_PATH)
    slices = rb.load_jsonl(CACHE / "v4_slices.jsonl")
    art_slices: dict[str, list[int]] = {}
    chunk_to_slice: dict[tuple[str, int], int] = {}
    for s in slices:
        art_slices.setdefault(s["article_id"], []).append(s["slice_id"])
        for seq in s["seqs"]:
            chunk_to_slice[(s["article_id"], seq)] = s["slice_id"]
    l0_to_slice = [chunk_to_slice[(c["article_id"], c["seq"])] for c in chunks]
    art_all_map = {
        aid: sorted([slices[sid] for sid in sids], key=lambda x: (x["start_seq"], x["end_seq"]))
        for aid, sids in art_slices.items()
    }

    qexp: dict[str, dict] = {}
    for p in (CACHE / "ab_v3_qexp_p60.jsonl", ROOT / "runs" / "17_subagent_terms" / "terms.jsonl"):
        for r in rb.load_jsonl(p):
            if r.get("expanded") or r.get("terms"):
                qexp.setdefault(r["qid"], {
                    "qid": r["qid"], "terms": r.get("terms") or [], "expanded": r.get("expanded") or ""
                })
    terms16 = v4.load_terms16()

    V0 = v4.build_or_load_embeddings([c["text"] for c in chunks], CACHE / "emb_v3_A_l0", "", "", 32, 16)
    Vs = v4.build_or_load_embeddings([s["text"] for s in slices], CACHE / "emb_v4_slice", "", "", 32, 16)
    skel_ids, skel_texts = v4.build_skeletons(list(art_slices), chunks, kb)
    Vk = v4.build_or_load_embeddings(skel_texts, CACHE / "emb_v4_skel", "", "", 32, 16)
    bm_article = bm25_mod.ArticleBM25.load()
    bm_slice = ChunkBM25([s["text"] for s in slices])

    qvec_cache: dict[str, np.ndarray] = {}
    for r in rb.load_jsonl(CACHE / "qvec_bge_m3.jsonl"):
        v = np.asarray(r["v"], dtype="float32")
        qvec_cache[r["q"]] = v / (np.linalg.norm(v) or 1e-9)

    ew = rb.load_jsonl(ROOT / "data" / "raw" / "wixqa_expertwritten.jsonl")
    by_qid = {
        f"expertwritten-{i:04d}": {**row, "qid": f"expertwritten-{i:04d}"}
        for i, row in enumerate(ew)
    }

    batches = {
        "p60": {
            "qids": rb.load_qids(ROOT / "runs" / "index" / "probe60.jsonl"),
            "rerank": [CACHE / "rerank_v4_p60.jsonl", CACHE / "rerank_v4_1_p60.jsonl"],
            "intra": CACHE / "rerank_v4_4_intra_p60.jsonl",
            "ctx": CACHE / "ctx_v4_4_p60.jsonl",
        },
        "p60v2": {
            "qids": rb.load_qids(ROOT / "runs" / "index" / "probe60_v2.jsonl"),
            "rerank": [CACHE / "rerank_v4_4_p60v2.jsonl"],
            "intra": CACHE / "rerank_v4_4_intra_p60v2.jsonl",
            "ctx": CACHE / "ctx_v4_4_p60v2.jsonl",
        },
    }

    report: dict = {
        "frozen": {
            "budget": 13000,
            "max_docs": 10,
            "rerank": "Qwen3-Reranker-8B cached scores (no new call)",
            "trigger": "see NOTE.md 阶段 1（规则先于结果冻结）",
            "api_calls": 0,
        },
        "batches": {},
    }
    rows_all: list[dict] = []

    for tag, spec in batches.items():
        qids = spec["qids"]
        rk = rb.load_rerank(spec["rerank"])
        ctx_rows = {r["qid"]: r for r in rb.load_jsonl(spec["ctx"])}
        intra = {}
        for r in rb.load_jsonl(spec["intra"]):
            intra[r["qid"]] = {int(k): float(v) for k, v in (r.get("scores") or {}).items()}
        base = json.loads((OUT / f"baseline_{tag}.json").read_text(encoding="utf-8"))
        qbase_by_id = {x["qid"]: x for x in base["questions"]}

        b_rows = []
        t_batch = time.perf_counter()
        for n, qid in enumerate(qids, 1):
            q = by_qid[qid]
            ge = v4.qexp_with_guard(
                qid, q["question"], qexp[qid]["terms"], qexp[qid]["expanded"], terms16, glossary
            )
            cands, _pool_diag = v4.choose_candidates(
                qvec_cache[q["question"]], V0, Vs, Vk, l0_to_slice, slices, art_slices,
                skel_ids, bm_article, bm_slice, ge["expanded"],
            )
            cached = rk[qid]
            by_id = {c["slice_id"]: c for c in cands}
            cands = [by_id[i] for i in cached["ids"]]
            scores = cached["scores"]

            recs = rb.art_rank_v44(qid, q["question"], cands, scores, kb, glossary, art_all_map)
            a_picked, a_diag = v4.select_top_articles_v44(
                qid, q["question"], cands, scores, kb, glossary, art_all_map, max_docs=10
            )
            known = {c["slice_id"]: float(sc) for c, sc in zip(cands, scores)}
            known.update(intra.get(qid, {}))
            full_scores = known
            a_items, a_asm_diag = v4.assemble_v44_docs(
                qid, q["question"], a_picked, full_scores, kb, art_all_map,
                budget=13000, sel_diag=a_diag,
            )

            ctx = ctx_rows[qid]
            if [x["article_id"] for x in a_items] != [x["article_id"] for x in ctx["items"]]:
                raise RuntimeError(f"{qid}: A 装配与缓存 ctx 不一致")

            qbase = qbase_by_id[qid]
            fired, reason, subqs = trigger_and_subquestions(
                q["question"], qbase, bm_article, ctx["diag"]
            )
            b_picked, added, dropped, blocked, slot_replacements = moved_records(
                a_picked, recs, qid, q, subqs, qexp[qid], terms16, glossary, bm_slice, slices
            )
            b_items, b_asm_diag = v4.assemble_v44_docs(
                qid, q["question"], b_picked, full_scores, kb, art_all_map,
                budget=13000, sel_diag=a_diag,
            )

            gold = set(qbase["gold"])
            a_top = {r["article_id"] for r in a_picked}
            b_top = {r["article_id"] for r in b_picked}
            a_body = {x["article_id"] for x in a_items}
            b_body = {x["article_id"] for x in b_items}
            a_body_text = "\n".join(x["text"] for x in a_items)
            b_body_text = "\n".join(x["text"] for x in b_items)
            terms = gold_proxy_terms(q["answer"])
            a_proxy = proxy_coverage(terms, a_body_text)
            b_proxy = proxy_coverage(terms, b_body_text)
            a_state = state_of(gold, a_top)
            b_state = state_of(gold, b_top)
            row = {
                "qid": qid,
                "batch": tag,
                "question": q["question"],
                "gold": sorted(gold),
                "triggered": fired,
                "trigger_reason": reason,
                "subquestions": subqs,
                "a_top10": [r["article_id"] for r in a_picked],
                "b_top10": [r["article_id"] for r in b_picked],
                "a_body_ids": sorted(a_body),
                "b_body_ids": sorted(b_body),
                "a_state": a_state,
                "b_state": b_state,
                "a_recall": round(len(gold & a_top) / len(gold), 6),
                "b_recall": round(len(gold & b_top) / len(gold), 6),
                "a_gold_in_body": len(gold & a_body),
                "b_gold_in_body": len(gold & b_body),
                "a_proxy_terms": a_proxy,
                "b_proxy_terms": b_proxy,
                "a_chars": a_asm_diag.get("total_chars", 0),
                "b_chars": b_asm_diag.get("total_chars", 0),
                "added": added,
                "dropped": dropped,
                "slot_replacements": slot_replacements,
                "blocked_no_rerank": blocked,
                "subq_calls": len(subqs),
                "api_calls": 0,
            }
            b_rows.append(row)
            rows_all.append(row)
            if n % 20 == 0:
                print(f"  [{tag}] {n}/{len(qids)}", flush=True)

        elapsed = time.perf_counter() - t_batch
        n_trig = sum(1 for r in b_rows if r["triggered"])
        n_subq = sum(r["subq_calls"] for r in b_rows)
        n_added = sum(len(r["added"]) for r in b_rows)
        report["batches"][tag] = {
            "n": len(b_rows),
            "triggered": n_trig,
            "subq_calls": n_subq,
            "added_top10_docs": n_added,
            "slot_replacements": sum(r["slot_replacements"] for r in b_rows),
            "blocked_no_rerank": sum(r["blocked_no_rerank"] for r in b_rows),
            "elapsed_sec": round(elapsed, 2),
            "api_calls": 0,
        }
        (OUT / f"ab_{tag}.json").write_text(
            json.dumps(b_rows, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    report["rows"] = rows_all
    report["total_elapsed_sec"] = round(time.perf_counter() - t_start, 2)
    (OUT / "ab_results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nDONE {report['total_elapsed_sec']}s", flush=True)


if __name__ == "__main__":
    main()
