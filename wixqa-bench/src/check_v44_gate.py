"""v4.4 离线防退步双层关卡检查（端到端开跑前必验）。

硬阻断关卡（5 项任一失败 exit 1）：
1. 60/60 题同篇区间重叠 overlap_pairs == 0；
2. 60/60 题 total_chars + n_docs - 1 <= budget；
3. 文章级 all_hit >= 51/60；
4. 41 道高分基线题（probe60.jsonl 中 r0_f >= 0.7）相对 baseline-ctx 新增文章掉榜数 == 0；
5. 60 题平均金标文章喂入字符 avg_gold_chars >= 1349。

软复核关卡（不阻断，但打印详情供人工核对）：
- 41 道高分题中单题 gold_chars 相对 baseline-ctx 缩减 > 30% 的题目。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from metrics import retrieval_hit, retrieval_recall  # noqa: E402


def _load_map(path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                r = json.loads(line)
                out[r["qid"]] = r
    return out


def _gold_chars(ctx_row: dict, gold_ids: set[str]) -> int:
    return sum(len(it["text"]) for it in ctx_row.get("items", []) if it.get("article_id") in gold_ids)


def _check_seq_overlap(ctx_row: dict) -> int:
    by_art: dict[str, list[tuple[int, int]]] = {}
    for it in ctx_row.get("items", []):
        sr = it.get("seq_range")
        if sr and len(sr) == 2:
            by_art.setdefault(it["article_id"], []).append((int(sr[0]), int(sr[1])))
    overlaps = 0
    for segs in by_art.values():
        for i in range(len(segs)):
            for j in range(i + 1, len(segs)):
                a0, a1 = segs[i]
                b0, b1 = segs[j]
                if not (a1 < b0 or a0 > b1):
                    overlaps += 1
    return max(overlaps, int((ctx_row.get("diag") or {}).get("overlap_pairs", 0)))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ctx", default="data/cache/ctx_v4_4_p60.jsonl")
    ap.add_argument("--baseline-ctx", default="data/cache/ctx_v4_3_p60.jsonl")
    ap.add_argument("--probe", default="runs/index/probe60.jsonl")
    ap.add_argument("--budget", type=int, default=13000)
    ap.add_argument("--min-all-hit", type=int, default=51)
    ap.add_argument("--min-avg-gold-chars", type=float, default=1348.9)
    args = ap.parse_args()

    def _p(s: str) -> Path:
        p = Path(s)
        return p if p.is_absolute() else ROOT / p

    ctx_path = _p(args.ctx)
    base_path = _p(args.baseline_ctx)
    probe_path = _p(args.probe)

    probe_rows = [json.loads(l) for l in probe_path.open(encoding="utf-8") if l.strip()]
    ew = [json.loads(l) for l in (ROOT / "data/raw/wixqa_expertwritten.jsonl").open(encoding="utf-8") if l.strip()]
    ew_by_qid = {f"expertwritten-{i:04d}": r for i, r in enumerate(ew)}

    ctx_map = _load_map(ctx_path)
    base_map = _load_map(base_path)

    qids = [r["qid"] for r in probe_rows]
    assert len(qids) == 60, f"probe 题数异常: {len(qids)}"
    missing = [q for q in qids if q not in ctx_map]
    if missing:
        raise SystemExit(f"[FAIL] {ctx_path} 缺少 {len(missing)} 题: {missing[:5]}")

    overlap_bad = []
    budget_bad = []
    all_hits = 0
    recalls = []
    gold_chars_list = []
    base_gold_chars_list = []

    hi_qids = [r["qid"] for r in probe_rows if float(r.get("r0_f", 0.0)) >= 0.7]
    hi_hits_new = 0
    hi_hits_base = 0
    hi_newly_dropped = []
    soft_shrink_alerts = []

    for r in probe_rows:
        qid = r["qid"]
        gids = ew_by_qid[qid]["article_ids"]
        gset = set(gids)
        row = ctx_map[qid]
        brow = base_map[qid]

        ov = _check_seq_overlap(row)
        if ov > 0:
            overlap_bad.append((qid, ov))

        items = row.get("items", [])
        tot_chars = sum(len(x["text"]) for x in items)
        eff_chars = tot_chars + max(0, len(items) - 1)
        if eff_chars > args.budget:
            budget_bad.append((qid, tot_chars, len(items), eff_chars))

        ids_new = [x["article_id"] for x in items]
        ids_base = [x["article_id"] for x in brow.get("items", [])]
        h_new = int(retrieval_hit(ids_new, gids))
        h_base = int(retrieval_hit(ids_base, gids))
        all_hits += h_new
        recalls.append(retrieval_recall(ids_new, gids))

        gc_new = _gold_chars(row, gset)
        gc_base = _gold_chars(brow, gset)
        gold_chars_list.append(gc_new)
        base_gold_chars_list.append(gc_base)

        if qid in hi_qids:
            hi_hits_new += h_new
            hi_hits_base += h_base
            if h_base == 1 and h_new == 0:
                hi_newly_dropped.append(qid)
            if gc_base > 0 and gc_new < gc_base * 0.70:
                pct = (gc_new - gc_base) / gc_base * 100.0
                soft_shrink_alerts.append((qid, gc_base, gc_new, pct, brow, row, gset))

    avg_gc_new = sum(gold_chars_list) / len(gold_chars_list)
    avg_gc_base = sum(base_gold_chars_list) / len(base_gold_chars_list)
    avg_tot = sum(sum(len(x["text"]) for x in ctx_map[q]["items"]) for q in qids) / len(qids)

    gates = [
        ("1. 同篇区间重叠 == 0", len(overlap_bad) == 0, f"bad={len(overlap_bad)} {overlap_bad[:3]}"),
        ("2. total_chars+n_docs-1 <= budget", len(budget_bad) == 0, f"bad={len(budget_bad)} {budget_bad[:3]} (avg={avg_tot:.1f})"),
        (f"3. all_hit >= {args.min_all_hit}/60", all_hits >= args.min_all_hit, f"{all_hits}/60 ({all_hits/60:.4f}), recall={sum(recalls)/60:.4f}"),
        ("4. 41 高分题零新增掉榜", len(hi_newly_dropped) == 0, f"hi_n={len(hi_qids)} hit={hi_hits_new}/{len(hi_qids)} (base={hi_hits_base}/{len(hi_qids)}) dropped={hi_newly_dropped}"),
        (f"5. avg_gold_chars >= {args.min_avg_gold_chars:.0f}", avg_gc_new >= args.min_avg_gold_chars, f"{avg_gc_new:.1f} (base={avg_gc_base:.1f}, diff={avg_gc_new - avg_gc_base:+.1f})"),
    ]

    print(f"=== v4.4 离线双层关卡报告 ({ctx_path.name} vs {base_path.name}) ===")
    all_pass = True
    for name, ok, detail in gates:
        tag = "PASS" if ok else "FAIL"
        if not ok:
            all_pass = False
        print(f"  [{tag}] {name:34s} | {detail}")

    print(f"\n[SOFT GATE] 高分题金标字数缩减 >30%: {len(soft_shrink_alerts)}/{len(hi_qids)}")
    for qid, gc_b, gc_n, pct, brow, row, gset in soft_shrink_alerts:
        print(f"  - {qid}: {gc_b} -> {gc_n} ({pct:+.1f}%)")
        b_txt = "\n".join(x["text"] for x in brow["items"] if x["article_id"] in gset)
        n_txt = "\n".join(x["text"] for x in row["items"] if x["article_id"] in gset)
        print(f"      BASE: {b_txt[:180].replace(chr(10), ' ')!r}")
        print(f"      NEW : {n_txt[:180].replace(chr(10), ' ')!r}")

    if not all_pass:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
