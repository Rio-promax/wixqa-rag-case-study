"""从 runs/**/*.jsonl 现算端到端指标与逐题配对对照（90% bootstrap CI）。

用法示例：
  python src/paired_report.py \
    --main runs/27_v4_1_rank_asm_p60/v4_1_p60_s3.jsonl \
    --base 26_v4=runs/26_v4_p60/v4_p60_cap1merge.jsonl \
    --base 24A=runs/24_ab_v3_A_p60/ab_v3_A_p60.jsonl \
    --base 14-4=runs/14_A_line/step4_e2e/probe60.jsonl \
    --out-dir runs/27_v4_1_rank_asm_p60 --stem paired_vs_26_24A_14-4
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent


def load(path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                r = json.loads(line)
                out[r["qid"]] = r
    return out


def _avg_defined(vals: list) -> float | None:
    xs = [v for v in vals if v is not None]
    return round(sum(xs) / len(xs), 4) if xs else None


def summary(recs: list[dict]) -> dict:
    n = len(recs)
    m = [r["metrics"] for r in recs]
    avg = lambda f: round(sum(f(r) for r in recs) / n, 4)
    return {
        "n": n,
        "factuality": round(sum(x["factuality"] for x in m) / n, 4),
        "context_recall": _avg_defined([x.get("context_recall") for x in m]),
        "groundedness": round(sum(x.get("groundedness") or 0 for x in m) / n, 4),
        "retrieval_hit": round(sum(x["retrieval_hit"] for x in m) / n, 4),
        "retrieval_recall": round(sum(x["retrieval_recall"] for x in m) / n, 4),
        "prompt_chars": avg(lambda r: r["prompt_chars"]),
        "total_tokens": avg(lambda r: r["usage"]["total_tokens"]),
        "latency_ms": avg(lambda r: r["latency_ms"]["total"]),
        "avg_docs": avg(lambda r: len(set(r["retrieved_article_ids"]))),
        "avg_segments": avg(lambda r: len(r["contexts"])),
        "err": sum(1 for r in recs if r.get("error")),
        "missing_judge": sum(1 for r in recs if r.get("metrics", {}).get("factuality") is None),
        "judge_samples": sorted({r.get("judge_samples") for r in recs}),
        "judge_model": sorted({r.get("judge_model") for r in recs if r.get("judge_model")}),
        "answer_model": sorted({r.get("model") for r in recs if r.get("model")}),
    }


def ci90(d: np.ndarray) -> tuple[float, float]:
    if len(d) == 0:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(0)
    bs = d[rng.integers(0, len(d), (5000, len(d)))].mean(axis=1)
    lo, hi = np.percentile(bs, [5, 95])
    return round(float(lo), 4), round(float(hi), 4)


def paired(main: dict[str, dict], base: dict[str, dict], qids: list[str]) -> dict:
    dF = np.array([main[q]["metrics"]["factuality"] - base[q]["metrics"]["factuality"] for q in qids])
    cr_pairs = [
        main[q]["metrics"]["context_recall"] - base[q]["metrics"]["context_recall"]
        for q in qids
        if main[q]["metrics"].get("context_recall") is not None
        and base[q]["metrics"].get("context_recall") is not None
    ]
    dCR = np.array(cr_pairs) if cr_pairs else np.array([])
    hm = np.array([main[q]["metrics"]["retrieval_hit"] for q in qids])
    hb = np.array([base[q]["metrics"]["retrieval_hit"] for q in qids])
    lo, hi = ci90(dF)
    lo_cr, hi_cr = ci90(dCR)
    return {
        "dF": round(float(dF.mean()), 4),
        "dF_ci90": [lo, hi],
        "dCR": round(float(dCR.mean()), 4) if len(dCR) else None,
        "dCR_ci90": [lo_cr, hi_cr] if len(dCR) else None,
        "win": int((dF > 0).sum()),
        "lose": int((dF < 0).sum()),
        "tie": int((dF == 0).sum()),
        "hit_main": int(hm.sum()),
        "hit_base": int(hb.sum()),
        "hit_both": int(((hm > 0) & (hb > 0)).sum()),
        "hit_main_only": int(((hm > 0) & (hb == 0)).sum()),
        "hit_base_only": int(((hm == 0) & (hb > 0)).sum()),
    }


def fmt(v: float, digits: int = 3) -> str:
    return f"{v:.{digits}f}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--main", required=True)
    ap.add_argument("--base", action="append", required=True, metavar="LABEL=PATH")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--stem", required=True)
    ap.add_argument("--main-label", default="main")
    args = ap.parse_args()

    main_path = ROOT / args.main if not Path(args.main).is_absolute() else Path(args.main)
    main_recs = load(main_path)
    bases: list[tuple[str, dict[str, dict]]] = []
    for spec in args.base:
        label, path = spec.split("=", 1)
        p = ROOT / path if not Path(path).is_absolute() else Path(path)
        bases.append((label, load(p)))

    qids = sorted(set(main_recs) & set.intersection(*(set(b) for _, b in bases)))
    if len(qids) != len(main_recs):
        print(f"[warn] 配对题数 {len(qids)} != 主 run 题数 {len(main_recs)}")

    s_main = summary([main_recs[q] for q in qids])
    s_bases = {label: summary([b[q] for q in qids]) for label, b in bases}
    p_bases = {label: paired(main_recs, b, qids) for label, b in bases}

    metrics = {
        "note": "所有数字直接现算自 jsonl；90% CI = 5000 次有放回 bootstrap（np.random.default_rng(0)，percentile 5/95）",
        "main": {"path": main_path.relative_to(ROOT).as_posix(), **s_main},
        "baselines": {
            label: {"path": spec.split("=", 1)[1], **s_bases[label], "paired": p_bases[label]}
            for label, spec in ((l, s) for l, s in zip((x[0] for x in bases), args.base))
        },
    }
    out_dir = ROOT / args.out_dir if not Path(args.out_dir).is_absolute() else Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    L = [f"# {args.main_label} 逐题配对对照", ""]
    L += [f"- 题集：`runs/index/probe60.jsonl`（{len(qids)} 题，按 qid 交集配对）", f"- 主 run：`{main_path.relative_to(ROOT).as_posix()}`（`judge_samples={s_main['judge_samples']}`）"]
    for label, spec in zip((x[0] for x in bases), args.base):
        L.append(f"- {label}：`{spec.split('=',1)[1]}`（`judge_samples={s_bases[label]['judge_samples']}`）")
    L += ["", "## 汇总（直接复算自 jsonl）", "", "| 指标 | " + " | ".join([args.main_label] + [l for l, _ in bases]) + " |", "|---|" + "---:|" * (1 + len(bases))]

    def row(name: str, key: str, digits: int = 3, scale: bool = False) -> str:
        vals = [s_main[key]] + [s_bases[l][key] for l, _ in bases]
        cells = []
        for v in vals:
            cells.append("n/a" if v is None else fmt(v * 100 if scale else v, digits) + ("%" if scale else ""))
        return f"| {name} | " + " | ".join(cells) + " |"

    L += [
        row("Factuality", "factuality", 4),
        row("Context Recall", "context_recall", 4),
        row("Groundedness", "groundedness", 4),
        row("retrieval_hit（全命中）", "retrieval_hit", 4),
        row("retrieval_recall", "retrieval_recall", 4),
        row("平均 prompt 字符", "prompt_chars", 1),
        row("平均 total token", "total_tokens", 1),
        row("平均延迟 ms", "latency_ms", 1),
        "",
        "## 配对检验（同题逐题，90% bootstrap CI）",
        "",
    ]
    for label, _ in bases:
        p = p_bases[label]
        L += [
            f"- **vs {label}**：ΔF **{p['dF']:+.4f}**，90% CI **[{p['dF_ci90'][0]:+.4f}, {p['dF_ci90'][1]:+.4f}]**"
            + ("（跨 0）" if p["dF_ci90"][0] <= 0 <= p["dF_ci90"][1] else "（不跨 0）")
            + f"；涨 {p['win']} / 跌 {p['lose']} / 平 {p['tie']}。"
            + (
                f"ΔCR {p['dCR']:+.4f}，90% CI [{p['dCR_ci90'][0]:+.4f}, {p['dCR_ci90'][1]:+.4f}]。"
                if p["dCR"] is not None
                else "ΔCR 不可配对（该基线 CR 为 null / `--skip-cr`）。"
            ),
            f"  - all_hit：主 {p['hit_main']}/{len(qids)} vs {label} {p['hit_base']}/{len(qids)}；主独中 {p['hit_main_only']} / {label} 独中 {p['hit_base_only']}。",
        ]
    L += ["", "## 逐题对照", "", "| qid | n_gold | " + " | ".join([f"{args.main_label} F"] + [f"{l} F" for l, _ in bases]) + " | " + " | ".join([f"Δ{l}" for l, _ in bases]) + f" | {args.main_label} CR | {args.main_label} hit | {args.main_label} 字符 |", "|---|" + "---:|" * (4 + 2 * len(bases))]
    for q in qids:
        m = main_recs[q]
        fmain = m["metrics"]["factuality"]
        fs = [b[q]["metrics"]["factuality"] for _, b in bases]
        cells = [fmt(fmain, 3)] + [fmt(x, 3) for x in fs] + [fmt(fmain - x, 3) for x in fs]
        L.append(
            f"| {q} | {len(m['gold_article_ids'])} | " + " | ".join(cells)
            + f" | {fmt(m['metrics']['context_recall'],3)} | {int(m['metrics']['retrieval_hit']>0)} | {m['prompt_chars']} |"
        )
    L += ["", "> Δ = 主 run 减对照。评委次数不同的行只作方向参考；`judge_samples=1` 的单题噪声约 0.083，60 题均值约 ±0.01–0.02。", ""]
    (out_dir / f"{args.stem}.md").write_text("\n".join(L), encoding="utf-8")

    print(f"-> {out_dir / 'metrics.json'}")
    print(f"-> {out_dir / (args.stem + '.md')}")
    print(json.dumps({"main": s_main, "paired": p_bases}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
