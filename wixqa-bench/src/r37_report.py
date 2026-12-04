"""R37 收尾：合并主 run + 失败/缺评题补跑 -> final.jsonl，现算主指标、配对检验与定向追踪表。

不覆盖任何既有 jsonl：主 run 原文件只读；补跑单独存放；只有在 final 不存在时才新写 final。

用法：
  .venv312/Scripts/python.exe src/r37_report.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import paired_report as pr  # noqa: E402

RUN_DIR = ROOT / "runs" / "37_v4_6_struct_25k_sol_p60"
MAIN = RUN_DIR / "v4_6_struct_25k_sol.jsonl"
RETRY = RUN_DIR / "v4_6_struct_25k_retry.jsonl"
FINAL = RUN_DIR / "v4_6_struct_25k_sol_final.jsonl"
PROBE = ROOT / "runs" / "index" / "probe60.jsonl"

BASES = {
    "R36-v4.5": "runs/36_v4_5_top5_25k_sol_p60/v4_5_top5_25k_sol_deepv2_final.jsonl",
    "R35-deep_v2": "runs/35_v5_sol_deepv2_p60/v5_sol_deepv2_mt1500_final.jsonl",
    "R32-v4.4": "runs/32_v4_4_p60/v4_4_deep_mt1500_sol.jsonl",
    "R30-deep": "runs/30_v4_3_deep_prompt_p60/deep_p60_sol.jsonl",
    "R14-4": "runs/index/rejudge_gpt61sol/14_4_p60_sol_final.jsonl",
    "R06-R0": "runs/index/rejudge_gpt61sol/06_R0_p60_sol_final.jsonl",
}
# 用户要求的定向追踪组
HEAD_DILUTION = ["0027", "0061", "0034", "0113", "0058", "0178", "0198"]
LONG_WINNERS = ["0079", "0098", "0106", "0107", "0054", "0096", "0110", "0108"]
TRACK_QIDS = HEAD_DILUTION + LONG_WINNERS


def qid_num(qid: str) -> str:
    return qid.split("-")[-1]


def ci_mean(xs: list[float]) -> tuple[float, float]:
    d = np.asarray(xs, dtype=float)
    bs = d[np.random.default_rng(0).integers(0, len(d), (5000, len(d)))].mean(axis=1)
    return tuple(round(float(v), 4) for v in np.percentile(bs, [5, 95]))


def fmt_ci(ci) -> str:
    return "n/a" if ci is None else f"[{ci[0]:+.4f}, {ci[1]:+.4f}]"


def valid(rec: dict, qid: str) -> None:
    m = rec.get("metrics") or {}
    assert qid == rec["qid"], f"qid 错位: {qid} vs {rec['qid']}"
    assert not rec.get("error"), f"{qid}: error={rec['error']}"
    assert rec.get("answer"), f"{qid}: answer 为空"
    for k in ("factuality", "context_recall", "groundedness"):
        assert m.get(k) is not None, f"{qid}: 缺评 {k}"


def finalize() -> tuple[list[dict], str]:
    """取最终记录；只在需要时新写 final，不覆盖任何既有 jsonl。"""
    probe_qids = list(pr.load(PROBE))  # dict 保序，等价于 probe60.jsonl 的 qid 顺序
    assert len(probe_qids) == 60
    main = pr.load(MAIN)
    retry = pr.load(RETRY) if RETRY.exists() else {}
    if FINAL.exists():
        recs_map = pr.load(FINAL)
        assert len(recs_map) == 60, f"final 不是 60 题：{len(recs_map)}"
        for q in probe_qids:
            assert q in recs_map, f"final 缺题 {q}"
        recs = [recs_map[q] for q in probe_qids]
        path_label = FINAL.relative_to(ROOT).as_posix()
    elif retry:
        bad = [q for q in probe_qids if q in main and (
            main[q].get("error") or not main[q].get("answer")
            or any((main[q].get("metrics") or {}).get(k) is None
                   for k in ("factuality", "context_recall", "groundedness"))
        )]
        assert set(retry) == set(bad), f"补跑 qid 与失败题不一致：retry={sorted(retry)} bad={bad}"
        merged = []
        for q in probe_qids:
            r = retry.get(q) or main[q]
            valid(r, q)
            merged.append(r)
        with FINAL.open("w", encoding="utf-8") as fh:
            for r in merged:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        recs = merged
        path_label = FINAL.relative_to(ROOT).as_posix()
        print(f"-> {path_label}（补跑替换 {len(retry)} 题；主 run 原文件未改动）")
    else:
        assert len(main) == 60, f"主 run 不是 60 题：{len(main)}"
        recs = [main[q] for q in probe_qids]
        path_label = MAIN.relative_to(ROOT).as_posix()
    for q, r in zip(probe_qids, recs):
        valid(r, q)
    return recs, path_label


def verdict(ci, delta: float) -> str:
    if ci is None:
        return "n/a"
    if ci[0] > 0 or ci[1] < 0:
        return "通过" if delta > 0 else "失败"
    return "无差异（跨 0）"


def cell(v, digits: int = 3) -> str:
    return "—" if v is None else f"{v:.{digits}f}"


def main() -> None:
    recs, data_path = finalize()
    main_map = {r["qid"]: r for r in recs}
    base_maps = {label: pr.load(ROOT / p) for label, p in BASES.items()}
    qids = [r["qid"] for r in recs]

    s = pr.summary(recs)
    F = [r["metrics"]["factuality"] for r in recs]
    CR = [r["metrics"]["context_recall"] for r in recs]
    G = [r["metrics"]["groundedness"] for r in recs]
    H = [r["metrics"]["retrieval_hit"] for r in recs]
    ci = {
        "F": ci_mean(F),
        "CR": ci_mean(CR),
        "G": ci_mean(G),
        "all_hit": ci_mean(H),
        "retrieval_recall": ci_mean([r["metrics"]["retrieval_recall"] for r in recs]),
        "prompt_chars": ci_mean([r["prompt_chars"] for r in recs]),
        "total_tokens": ci_mean([r["usage"]["total_tokens"] for r in recs]),
        "latency_ms": ci_mean([r["latency_ms"]["total"] for r in recs]),
    }
    qc = {
        "n": len(recs),
        "err": sum(1 for r in recs if r.get("error")),
        "empty_answer": sum(1 for r in recs if not r.get("answer")),
        "missing_judge": sum(1 for r in recs if any(
            r["metrics"].get(k) is None for k in ("factuality", "context_recall", "groundedness"))),
        "trunc": sum(1 for r in recs if r.get("truncated")),
    }

    paired_results = {}
    for label, base in base_maps.items():
        p = pr.paired(main_map, base, qids)
        p["dF_verdict"] = verdict(p["dF_ci90"], p["dF"])
        p["dCR_verdict"] = verdict(p["dCR_ci90"], p["dCR"]) if p["dCR"] is not None else "n/a"
        paired_results[label] = p

    # 定向追踪：逐题 F / CR / G，R35 CR 为 null（--skip-cr），显示为 —
    track = {}
    for q in TRACK_QIDS:
        key = qid_num(q)
        full_qid = f"expertwritten-{key}"
        if full_qid not in main_map:
            raise SystemExit(f"追踪 qid 不存在：{q}")
        row = {}
        for label, rec_map in [("R35", base_maps["R35-deep_v2"]),
                               ("R36", base_maps["R36-v4.5"]),
                               ("R37", main_map)]:
            m = rec_map[full_qid]["metrics"]
            row[label] = {k: m.get(k) for k in ("factuality", "context_recall", "groundedness")}
        row["dF_vs_R35"] = round(row["R37"]["factuality"] - row["R35"]["factuality"], 4)
        row["dF_vs_R36"] = round(row["R37"]["factuality"] - row["R36"]["factuality"], 4)
        cr36, cr37 = row["R36"]["context_recall"], row["R37"]["context_recall"]
        row["dCR_vs_R36"] = None if cr36 is None or cr37 is None else round(cr37 - cr36, 4)
        row["dCR_vs_R35"] = None  # R35 用 --skip-cr，CR 为 null，不可逐题配对
        track[key] = row

    L = [
        "# R37 逐题配对复算报告（v4.6 结构化 25K + deep_v2_struct / gpt-6.1-sol）",
        "",
        f"- 数据：`{data_path}`；题集 `runs/index/probe60.jsonl`（60 题），F×3 / G×1 / CR×1，未加 `--skip-cr`。",
        "- 所有数字直接现算自 jsonl；90% CI = 5,000 次有放回 bootstrap（np.random.default_rng(0)，percentile 5/95）。",
        "- 相对 R36 含 **2 个变量**（结构化 ctx + 中性目录全览 Prompt `deep_v2_struct`），**不可拆分归因**。",
        "- 作答与评委同为 `gpt-6.1-sol`，存在**同族自评风险**，F/CR/G 只作同尺子内部对照。",
        "- **holdout140 未开跑**。",
        "",
        "## 1. 主结果（现算）",
        "",
        "| 指标 | 值 | 90% CI |",
        "|---|---:|---:|",
        f"| Factuality (F) | {s['factuality']:.4f} | [{ci['F'][0]:.4f}, {ci['F'][1]:.4f}] |",
        f"| Context Recall (CR) | {s['context_recall']:.4f} | [{ci['CR'][0]:.4f}, {ci['CR'][1]:.4f}] |",
        f"| Groundedness (G) | {s['groundedness']:.4f} | [{ci['G'][0]:.4f}, {ci['G'][1]:.4f}] |",
        f"| all_hit（retrieval_hit=1 题数） | {int(round(s['retrieval_hit']*60))}/60 | [{ci['all_hit'][0]:.4f}, {ci['all_hit'][1]:.4f}] |",
        f"| retrieval_recall | {s['retrieval_recall']:.4f} | [{ci['retrieval_recall'][0]:.4f}, {ci['retrieval_recall'][1]:.4f}] |",
        f"| trunc | {qc['trunc']}/60 | — |",
        f"| error / 空答 / 缺评 | {qc['err']} / {qc['empty_answer']} / {qc['missing_judge']} | — |",
        f"| 平均 prompt 字符 | {s['prompt_chars']:,.1f} | [{ci['prompt_chars'][0]:,.1f}, {ci['prompt_chars'][1]:,.1f}] |",
        f"| 平均 total token | {s['total_tokens']:,.1f} | [{ci['total_tokens'][0]:,.1f}, {ci['total_tokens'][1]:,.1f}] |",
        f"| 平均延迟 ms | {s['latency_ms']:,.1f} | [{ci['latency_ms'][0]:,.1f}, {ci['latency_ms'][1]:,.1f}] |",
        "",
        "## 2. 配对检验（逐题，Δ = R37 − 对照；90% CI / 5,000 次 bootstrap）",
        "",
        "| 对照 | ΔF | 90% CI | 判定 | ΔCR | 90% CI | 判定 | 涨/跌/平 |",
        "|---|---:|---:|---|---:|---:|---|---:|",
    ]
    for label, p in paired_results.items():
        cr_cell = f"{p['dCR']:+.4f}" if p["dCR"] is not None else "n/a"
        L.append(
            f"| {label} | {p['dF']:+.4f} | {fmt_ci(p['dF_ci90'])} | {p['dF_verdict']} | "
            f"{cr_cell} | {fmt_ci(p['dCR_ci90'])} | {p['dCR_verdict']} | {p['win']}/{p['lose']}/{p['tie']} |"
        )
    L += [
        "",
        "> 判定规则：CI 跨 0 → 无差异；CI 不跨 0 且 Δ>0 → 通过；CI 不跨 0 且 Δ<0 → 失败。"
        "n=60 的分辨力约 ±0.035，小于 0.05 的点估计即使不跨 0 也应保守解读。",
        "",
        "## 3. 定向追踪表（R35 / R36 / R37 逐题 F、CR、G）",
        "",
        "- R36 头部稀释退化组：" + "、".join(qid_num(q) for q in HEAD_DILUTION) + "（验证结构化 ctx + 中性 Prompt 是否救回）。",
        "- R36 长文大涨组：" + "、".join(qid_num(q) for q in LONG_WINNERS) + "（验证 25K 内消化开销后是否保住红利）。",
        "- R35 用 `--skip-cr`，CR 为 null，表中记 `—`；ΔCR 只与 R36 配对。",
        "",
        "| 组 | qid | R35 F | R36 F | R37 F | ΔF vs R35 | ΔF vs R36 | R35 CR | R36 CR | R37 CR | ΔCR vs R36 | R35 G | R36 G | R37 G |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for group, qids_g in (("头部稀释退化", HEAD_DILUTION), ("长文大涨", LONG_WINNERS)):
        for q in qids_g:
            key = qid_num(q)
            r = track[key]
            L.append(
                f"| {group} | {key} | {cell(r['R35']['factuality'])} | {cell(r['R36']['factuality'])} | "
                f"{cell(r['R37']['factuality'])} | {r['dF_vs_R35']:+.3f} | {r['dF_vs_R36']:+.3f} | "
                f"{cell(r['R35']['context_recall'])} | {cell(r['R36']['context_recall'])} | "
                f"{cell(r['R37']['context_recall'])} | {cell(r['dCR_vs_R36'])} | "
                f"{cell(r['R35']['groundedness'])} | {cell(r['R36']['groundedness'])} | {cell(r['R37']['groundedness'])} |"
            )

    # 关键题的显式结论（描述性，不做小样本显著性宣称）
    def rescued(key: str) -> str:
        r = track[key]
        return "救回" if r["dF_vs_R36"] > 0 else ("打平" if r["dF_vs_R36"] == 0 else "未救回")

    def held(key: str) -> str:
        r = track[key]
        return "守住" if r["dF_vs_R35"] >= -0.05 else "回撤"

    L += [
        "",
        "### 关键题判定（描述性）",
        "",
        "- 头部稀释退化组重点四题：" + "；".join(
            f"`{k}` vs R36 {track[k]['dF_vs_R36']:+.3f} → {rescued(k)}（vs R35 {track[k]['dF_vs_R35']:+.3f}）"
            for k in ("0027", "0061", "0034", "0113")
        ) + "。",
        "- 长文大涨组重点三题：" + "；".join(
            f"`{k}` vs R35 {track[k]['dF_vs_R35']:+.3f}（vs R36 {track[k]['dF_vs_R36']:+.3f}）→ {held(k)}"
            for k in ("0079", "0106", "0107")
        ) + "。",
        "",
    ]

    (RUN_DIR / "paired_report.md").write_text("\n".join(L), encoding="utf-8")
    (RUN_DIR / "metrics.json").write_text(
        json.dumps({
            "data": data_path,
            "qc": qc,
            "main": s,
            "ci90": ci,
            "paired": paired_results,
            "tracking": track,
            "caveats": [
                "相对 R36 含 2 个变量（结构化 ctx + deep_v2_struct 中性 Prompt），不可拆分归因",
                "作答与评委同为 gpt-6.1-sol，存在同族自评风险",
                "holdout140 未开跑",
            ],
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"-> {(RUN_DIR / 'paired_report.md').relative_to(ROOT)}")
    print(f"-> {(RUN_DIR / 'metrics.json').relative_to(ROOT)}")
    print(json.dumps({"qc": qc, "main": s, "paired": paired_results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
