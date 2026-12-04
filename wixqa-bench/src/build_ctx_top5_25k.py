"""R36 离线上下文：v4.4 Top-10 冻结切片 + Top-1~5 放开全文 + 25K 硬封顶。

输入（只读）：
  data/cache/ctx_v4_4_p60.jsonl   冻结 L1 重排 Top-10 顺序与原切片
  data/raw/wix_kb_corpus.jsonl    按 article_id 取 KB 完整原文

规则：
  1. 每题 10 篇 Doc 全部保留 v4.4 原切片作为基线（article_id 顺序不变 -> all_hit 不掉）；
  2. 可扩充候选 = Top-1~5（索引 0..4）+ 任意排名中全文 <= 2,500 字的短文；
     单篇正文上限 12,000 字，保留 [Doc i] 标题前缀与 --- 分隔符；
  3. 按 Doc 1 -> Doc 5 顺序贪心，再处理排名 6-10 的短文；
     若放不下则只扩到剩余预算（至少净增 200 字）或回退原切片；
     总预算 sum(len(text)) + n_docs - 1 <= 25,000，绝不删 Doc 6-10。

输出：data/cache/ctx_v4_5_top5_25k_p60.jsonl（新文件，不覆盖任何既有缓存）

用法：
  .venv312/Scripts/python.exe src/build_ctx_top5_25k.py
"""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from metrics import retrieval_hit, retrieval_recall  # noqa: E402

CTX_V44 = ROOT / "data" / "cache" / "ctx_v4_4_p60.jsonl"
KB_PATH = ROOT / "data" / "raw" / "wix_kb_corpus.jsonl"
EW_PATH = ROOT / "data" / "raw" / "wixqa_expertwritten.jsonl"
PROBE_PATH = ROOT / "runs" / "index" / "probe60.jsonl"
OUT_PATH = ROOT / "data" / "cache" / "ctx_v4_5_top5_25k_p60.jsonl"

BUDGET = 25_000
SINGLE_CAP = 12_000
SHORT_ARTICLE_MAX = 2_500
MIN_GAIN = 200


def load_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def load_kb() -> dict[str, dict]:
    kb: dict[str, dict] = {}
    with KB_PATH.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            aid = str(r["id"])
            body = (r.get("contents") or "").strip()
            title = (r.get("title") or "").strip()
            if title and body.startswith(title):
                body = body[len(title):].lstrip("\n")
            kb[aid] = {"title": title, "body": body.strip()}
    return kb


def trim_body(text: str, limit: int) -> str:
    """按句末/段末落刀，保证不超 limit。"""
    if limit <= 0:
        return ""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    floor = int(limit * 0.6)
    best = max(cut.rfind(". "), cut.rfind(".\n"), cut.rfind("? "), cut.rfind("! "), cut.rfind("\n"))
    if best >= floor:
        cut = cut[: best + 1]
    return cut.rstrip()


def render_doc(idx: int, title: str, body: str, n_docs: int) -> str:
    prefix = f"[Doc {idx + 1}] {title}\n"
    suffix = "\n---\n" if idx < n_docs - 1 else "\n"
    return prefix + body + suffix


def effective_chars(texts: list[str]) -> int:
    return sum(len(t) for t in texts) + max(0, len(texts) - 1)


def main() -> None:
    kb = load_kb()
    v44 = load_jsonl(CTX_V44)
    ew = load_jsonl(EW_PATH)
    ew_by_qid = {f"expertwritten-{i:04d}": r for i, r in enumerate(ew)}
    probe_qids = [r["qid"] for r in load_jsonl(PROBE_PATH)]
    assert len(v44) == 60 and len(probe_qids) == 60

    out_rows: list[dict] = []
    stats: dict[str, list] = {
        "expanded": [], "partial": [], "fallback": [],
        "chars": [], "gold_chars": [], "hit": [], "recall": [],
        "b_coverage": [], "b_v44_coverage": [], "overlap": [],
    }
    v44_map = {r["qid"]: r for r in v44}

    for row in v44:
        qid = row["qid"]
        items = copy.deepcopy(row.get("items") or [])
        # v4.4 实际分布：54 题 10 篇、4 题 9 篇、1 题 8 篇、1 题 3 篇；
        # 本轮只增不删，逐题保底原 v4.4 篇数（不强行补篇）。
        assert 1 <= len(items) <= 10, f"{qid}: v4.4 文档数异常 {len(items)}"
        n_docs = len(items)
        texts = [it["text"] for it in items]
        base_total = sum(len(t) for t in texts)
        base_eff = effective_chars(texts)

        # B 类：金标文章全文 <= 2500 字且进入 v4.4 top10（共 19 题）
        gids = set(ew_by_qid[qid]["article_ids"])
        b_docs = [
            it["article_id"] for it in items
            if it["article_id"] in gids and 0 < len(kb.get(it["article_id"], {}).get("body", "")) <= SHORT_ARTICLE_MAX
        ]

        # Pass 1: Top-1~5；Pass 2: 排名 6-10 的短文（<=2500 字）
        order = list(range(min(5, n_docs))) + [
            i for i in range(5, n_docs)
            if 0 < len(kb.get(items[i]["article_id"], {}).get("body", "")) <= SHORT_ARTICLE_MAX
        ]
        # 预算预留：金标短文（B 类）即使在排名 6-10 也要优先腾出全文所需字符，
        # 否则前 5 篇长文贪心会把 25K 吃光，B 类修复目标落空。
        b_reserve: dict[int, int] = {}
        for aid in b_docs:
            idx = next(i for i, it in enumerate(items) if it["article_id"] == aid)
            rec_b = kb[aid]
            full_b = trim_body(rec_b["body"], SINGLE_CAP)
            new_b = render_doc(idx, rec_b["title"], full_b, n_docs)
            gain = max(0, len(new_b) - len(texts[idx]))
            if gain >= MIN_GAIN:
                b_reserve[idx] = gain
        reserve_total = sum(b_reserve.values())
        max_reserve = max(0, BUDGET - base_eff - 500)
        reserve_scale = min(1.0, max_reserve / reserve_total) if reserve_total else 1.0
        b_reserve = {i: int(g * reserve_scale) for i, g in b_reserve.items()}

        for idx in order:
            aid = items[idx]["article_id"]
            rec = kb.get(aid)
            if not rec or not rec["body"]:
                continue
            full = trim_body(rec["body"], SINGLE_CAP)
            old_text = texts[idx]
            if len(full) <= len(old_text) + MIN_GAIN:
                continue
            new_text = render_doc(idx, rec["title"] or old_text.split("\n", 1)[0][7:], full, n_docs)
            other = sum(len(t) for j, t in enumerate(texts) if j != idx)
            # 非 B 类文档只能使用扣除预留后的预算；B 类文档自身可动用预留。
            eff_budget = BUDGET - (reserve_total * reserve_scale - b_reserve.get(idx, 0))
            # 允许的最大正文长度（含标题前缀、分隔符与 n-1 个拼接换行）
            allowance = int(eff_budget) - (other + n_docs - 1) - len(render_doc(idx, rec["title"], "", n_docs))
            if len(new_text) + other + n_docs - 1 <= eff_budget:
                texts[idx] = new_text
                stats["expanded"].append((qid, idx + 1, len(old_text), len(new_text)))
            elif allowance >= len(old_text) + MIN_GAIN:
                partial = trim_body(full, allowance)
                cand = render_doc(idx, rec["title"], partial, n_docs)
                if len(cand) > len(old_text) + MIN_GAIN:
                    texts[idx] = cand
                    stats["partial"].append((qid, idx + 1, len(old_text), len(cand)))
                else:
                    stats["fallback"].append((qid, idx + 1, "partial-too-small"))
            else:
                stats["fallback"].append((qid, idx + 1, "budget"));

        for it, t in zip(items, texts):
            it["text"] = t
        new_total = sum(len(t) for t in texts)
        new_eff = effective_chars(texts)
        assert new_eff <= BUDGET, f"{qid}: 超预算 {new_eff}"

        # 同篇区间重叠（本轮沿用 v4.4 切片顺序，应恒为 0）
        ov = 0
        by_art: dict[str, list] = {}
        for it in items:
            sr = it.get("seq_range")
            if sr:
                by_art.setdefault(it["article_id"], []).append(tuple(sr))
        for segs in by_art.values():
            for a in range(len(segs)):
                for b in range(a + 1, len(segs)):
                    if not (segs[a][1] < segs[b][0] or segs[a][0] > segs[b][1]):
                        ov += 1

        ids = [it["article_id"] for it in items]
        hit = int(retrieval_hit(ids, list(gids)))
        stats["hit"].append(hit)
        stats["recall"].append(retrieval_recall(ids, list(gids)))
        stats["chars"].append(new_total)
        stats["gold_chars"].append(sum(len(t) for it, t in zip(items, texts) if it["article_id"] in gids))
        stats["overlap"].append(ov)
        if b_docs:
            bmap = {it["article_id"]: it["text"] for it in items}
            v44map = {it["article_id"]: it["text"] for it in v44_map[qid]["items"]}
            # 题级口径：该题所有金标短文均全文覆盖才算 1 题
            stats["b_coverage"].append(int(all(
                len(kb[aid]["body"]) <= len(bmap[aid]) + 5 for aid in b_docs
            )))
            stats["b_v44_coverage"].append(int(all(
                aid in v44map and len(kb[aid]["body"]) <= len(v44map[aid]) + 5 for aid in b_docs
            )))

        diag = dict(row.get("diag") or {})
        diag.update({
            "v45_total_chars": new_total,
            "v45_effective_chars": new_eff,
            "v45_budget": BUDGET,
            "v44_effective_chars": base_eff,
            "v45_expanded_docs": sorted({idx + 1 for q, idx, *_ in stats["expanded"] if q == qid}),
            "v45_partial_docs": sorted({idx + 1 for q, idx, *_ in stats["partial"] if q == qid}),
        })
        out_rows.append({
            "qid": qid,
            "items": items,
            "contexts": texts,
            "n_segments": len(items),
            "diag": diag,
        })

    # ---------- 离线关卡 ----------
    n = len(out_rows)
    hits = sum(stats["hit"])
    avg_chars = sum(stats["chars"]) / n
    avg_gold = sum(stats["gold_chars"]) / n
    max_eff = max(r["diag"]["v45_effective_chars"] for r in out_rows)
    over_budget = sum(1 for r in out_rows if r["diag"]["v45_effective_chars"] > BUDGET)
    bc = sum(stats["b_coverage"])
    bv = sum(stats["b_v44_coverage"])
    bq = len(stats["b_coverage"])
    bdocs = sum(1 for r in out_rows for it in r["items"] if it["article_id"] in set(
        ew_by_qid[r["qid"]]["article_ids"]) and 0 < len(kb.get(it["article_id"], {}).get("body", "")) <= SHORT_ARTICLE_MAX)

    print("=== R36 离线关卡 ctx_v4_5_top5_25k_p60 ===")
    print(f"[{'PASS' if n == 60 else 'FAIL'}] n == 60: {n}")
    print(f"[{'PASS' if hits == 52 else 'FAIL'}] all_hit == 52/60: {hits}/60 (0 新增掉榜；article_id 与 v4.4 逐位相同)")
    print(f"[{'PASS' if over_budget == 0 else 'FAIL'}] 全部 total_chars+n_docs-1 <= {BUDGET}: 超预算 {over_budget} 题, max={max_eff}")
    print(f"[{'PASS' if max(stats['overlap']) == 0 else 'FAIL'}] 同篇区间重叠 == 0: max={max(stats['overlap'])}")
    print(f"avg_total_chars = {avg_chars:,.1f} (v4.4 avg 11,270.9)")
    print(f"avg_gold_chars  = {avg_gold:,.1f} (v4.4 1,725.5, Δ {avg_gold - 1725.5:+,.1f})")
    print(f"avg_ret_recall  = {sum(stats['recall'])/n:.4f}")
    print(f"B 类（金标短文<=2500字且进 v4.4 Top-10）{bq} 题 / 涉及 {bdocs} 篇金标短文："
          f"题级金标全文覆盖 v4.4 {bv}/{bq} ({bv/bq:.1%}) -> R36 {bc}/{bq} ({bc/bq:.1%})")
    print(f"扩充统计: full {len(stats['expanded'])} 篇, partial {len(stats['partial'])} 篇, fallback {len(stats['fallback'])} 篇")
    for q, idx, lo, hi in stats["partial"][:10]:
        print(f"  partial {q} Doc{idx}: {lo} -> {hi}")

    if not (n == 60 and hits == 52 and over_budget == 0 and max(stats["overlap"]) == 0):
        raise SystemExit("[FAIL] 离线硬关卡未通过，禁止开跑 E2E")

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as fh:
        for r in out_rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"-> {OUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
