"""R39 收尾：v4.8 锚点双向扩展配对复算（probe60_v2，主对照 v4.7 / 次对照 v4.4，实测 CR）。

只读主 run jsonl；若出现失败题，用同参数补跑的 *_retry.jsonl 合并为新 *_final.jsonl，
绝不覆盖主 run 或任何既有 jsonl。所有指标直接现算自 jsonl。

用法：
  .venv312/Scripts/python.exe src/r39_report.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import paired_report as pr  # noqa: E402

RUN_DIR = ROOT / "runs" / "39_v4_8_anchor_struct_p60v2"
PROBE = ROOT / "runs" / "index" / "probe60_v2.jsonl"

ARMS = {
    "R39 (v4.8)": {
        "label": "R39 · v4.8 anchor struct + deep_v2_struct",
        "main": RUN_DIR / "v4_8_anchor_struct.jsonl",
        "retry": RUN_DIR / "v4_8_anchor_struct_retry.jsonl",
        "final": RUN_DIR / "v4_8_anchor_struct_final.jsonl",
        "ctx": ROOT / "data" / "cache" / "ctx_v4_8_anchor_struct_p60v2.jsonl",
    },
    "Arm B (v4.7)": {
        "label": "R38 Arm B · v4.7 compact struct + deep_v2_struct",
        "final": ROOT / "runs" / "38_p60v2_ab" / "armB_v4_7_struct_final.jsonl",
        "ctx": ROOT / "data" / "cache" / "ctx_v4_7_compact_struct_p60v2.jsonl",
    },
    "Arm A (v4.4)": {
        "label": "R38 Arm A · v4.4 ctx + deep_v2",
        "final": ROOT / "runs" / "38_p60v2_ab" / "armA_v4_4_deepv2.jsonl",
        "ctx": ROOT / "data" / "cache" / "ctx_v4_4_p60v2.jsonl",
    },
}

TARGET_QIDS = [
    ("expertwritten-0031", "前缀截断曾冲掉7个状态词（重点修复靶点）"),
    ("expertwritten-0195", "overview软降权曾误伤排名3→7（重点修复靶点）"),
    ("expertwritten-0144", "长文注意力稀释回撤观察"),
    ("expertwritten-0068", "长金标截断观察"),
    ("expertwritten-0194", "超长金标截断观察"),
    ("expertwritten-0062", "v4.7高收益长文红利守住验证"),
    ("expertwritten-0078", "v4.7高收益扩充红利守住验证"),
]

CAVEATS = [
    "R39 相对 R38 Arm B 为单变量对照（仅换 ctx：v4.7 → v4.8，Prompt 同为 deep_v2_struct）",
    "R39 相对 R38 Arm A 含 2 个变量（ctx + Prompt），不可拆分归因",
    "作答与评委同为 gpt-6.1-sol，存在同族自评风险，F/CR/G 只作同尺子内部对照",
    "本轮只用 probe60_v2 新 60 题；剩余 80 题严格保留，未开跑",
]


def valid(rec: dict, qid: str) -> None:
    assert qid == rec["qid"], f"qid 错位：{qid} vs {rec['qid']}"
    assert not rec.get("error"), f"{qid}: error={rec['error']}"
    assert rec.get("answer"), f"{qid}: answer 为空"
    for k in ("factuality", "context_recall", "groundedness"):
        assert (rec.get("metrics") or {}).get(k) is not None, f"{qid}: 缺评 {k}"


def finalize(arm: dict) -> tuple[dict[str, dict], str]:
    qids = list(pr.load(PROBE))
    assert len(qids) == 60
    if arm.get("final") and arm["final"].exists():
        recs = pr.load(arm["final"])
        path_label = arm["final"].relative_to(ROOT).as_posix()
    elif arm.get("retry") and arm["retry"].exists():
        main = pr.load(arm["main"])
        retry = pr.load(arm["retry"])
        bad = [q for q in qids if q in main and (
            main[q].get("error") or not main[q].get("answer")
            or any((main[q].get("metrics") or {}).get(k) is None
                   for k in ("factuality", "context_recall", "groundedness"))
        )]
        missing = [q for q in qids if q not in main]
        assert set(retry) == set(bad + missing), f"补跑题与失败题不一致：retry={sorted(retry)} bad={sorted(bad+missing)}"
        merged = []
        for q in qids:
            r = retry.get(q) or main[q]
            valid(r, q)
            merged.append(r)
        with arm["final"].open("w", encoding="utf-8") as fh:
            for r in merged:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        recs = {r["qid"]: r for r in merged}
        path_label = arm["final"].relative_to(ROOT).as_posix()
        print(f"-> {path_label}（补跑替换 {len(retry)} 题；主 run 原文件未改动）")
    else:
        main = pr.load(arm["main"])
        assert len(main) == 60, f"主 run 不是 60 题：{len(main)}"
        recs = main
        path_label = arm["main"].relative_to(ROOT).as_posix()
    for q in qids:
        assert q in recs, f"缺题 {q}"
        valid(recs[q], q)
    return recs, path_label


def ci_mean(xs: list[float]) -> tuple[float, float]:
    d = np.asarray(xs, dtype=float)
    bs = d[np.random.default_rng(0).integers(0, len(d), (5000, len(d)))].mean(axis=1)
    return tuple(round(float(v), 4) for v in np.percentile(bs, [5, 95]))


def fmt_ci(ci) -> str:
    return "n/a" if ci is None else f"[{ci[0]:+.4f}, {ci[1]:+.4f}]"


def verdict(ci, delta: float) -> str:
    if ci is None:
        return "n/a"
    if ci[0] > 0 or ci[1] < 0:
        return "通过" if delta > 0 else "失败"
    return "无差异（CI 跨 0）"


def ctx_chars(path: Path) -> dict[str, float]:
    rows = pr.load(path)
    body, total, eff, segs = [], [], [], []
    for r in rows.values():
        items = r.get("items", [])
        d = r.get("diag") or {}
        if "v48_body_chars" in d:
            b = float(d["v48_body_chars"])
        elif "v47_body_chars" in d:
            b = float(d["v47_body_chars"])
        else:
            b = sum(len(x["text"]) for x in items)
        body.append(b)
        if "v48_total_chars" in d:
            t = float(d["v48_total_chars"])
        elif "v47_total_chars" in d:
            t = float(d["v47_total_chars"])
        else:
            t = sum(len(x["text"]) for x in items)
        total.append(t)
        eff.append(sum(len(c) for c in r["contexts"]) + max(0, len(r["contexts"]) - 1))
        segs.append(len(items))
    avg = lambda xs: round(sum(xs) / len(xs), 1)
    return {
        "avg_body_chars": avg(body), "max_body_chars": max(body),
        "avg_total_chars": avg(total), "avg_effective_chars": avg(eff),
        "max_effective_chars": max(eff), "avg_segments": avg(segs),
    }


def pair_diff(main_map: dict[str, dict], base_map: dict[str, dict], qids: list[str]) -> dict:
    p = pr.paired(main_map, base_map, qids)
    p["dF_verdict"] = verdict(p["dF_ci90"], p["dF"])
    p["dCR_verdict"] = verdict(p["dCR_ci90"], p["dCR"])
    d_g = np.array([main_map[q]["metrics"]["groundedness"] - base_map[q]["metrics"]["groundedness"] for q in qids])
    p["dG"] = round(float(d_g.mean()), 4)
    p["dG_ci90"] = ci_mean(d_g.tolist())
    p["dG_verdict"] = verdict(p["dG_ci90"], p["dG"])
    d_chars = np.array([main_map[q]["prompt_chars"] - base_map[q]["prompt_chars"] for q in qids])
    d_tok = np.array([main_map[q]["usage"]["total_tokens"] - base_map[q]["usage"]["total_tokens"] for q in qids])
    p["dPromptChars"] = round(float(d_chars.mean()), 1)
    p["dPromptChars_ci90"] = ci_mean(d_chars.tolist())
    p["dTokens"] = round(float(d_tok.mean()), 1)
    p["dTokens_ci90"] = ci_mean(d_tok.tolist())
    p["dTokens_pct"] = round(100.0 * d_tok.mean() / np.mean([base_map[q]["usage"]["total_tokens"] for q in qids]), 1)
    return p


def main() -> None:
    maps: dict[str, dict[str, dict]] = {}
    paths: dict[str, str] = {}
    for arm_name, arm in ARMS.items():
        maps[arm_name], paths[arm_name] = finalize(arm)

    qids = list(pr.load(PROBE))
    summaries = {k: pr.summary([v[q] for q in qids]) for k, v in maps.items()}
    chars = {k: ctx_chars(a["ctx"]) for k, a in ARMS.items()}
    qc = {}
    for k, recs in maps.items():
        qc[k] = {
            "n": len(recs),
            "err": sum(1 for q in qids if recs[q].get("error")),
            "empty_answer": sum(1 for q in qids if not recs[q].get("answer")),
            "missing_judge": sum(1 for q in qids if any(
                recs[q]["metrics"].get(x) is None for x in ("factuality", "context_recall", "groundedness"))),
            "trunc": sum(1 for q in qids if recs[q].get("truncated")),
        }

    p_vs_b = pair_diff(maps["R39 (v4.8)"], maps["Arm B (v4.7)"], qids)
    p_vs_a = pair_diff(maps["R39 (v4.8)"], maps["Arm A (v4.4)"], qids)

    L = [
        "# R39 配对复算报告（probe60_v2 新 60 题：v4.8 锚点双向扩展 vs v4.7 / v4.4）",
        "",
        f"- 题集：`runs/index/probe60_v2.jsonl`（60 题，与 probe60 交集 0）；配对按该顺序逐题对齐。",
        f"- 数据：R39 `{paths['R39 (v4.8)']}`；Arm B `{paths['Arm B (v4.7)']}`；Arm A `{paths['Arm A (v4.4)']}`。",
        "- 作答 `gpt-6.1-sol`、`--max-tokens 1500 --escalation bypass`；评委 `gpt-6.1-sol`，F×3 / G×1 / CR×1，**实测 CR**。",
        "- 所有数字直接现算自 jsonl；90% CI = 5,000 次有放回 bootstrap（np.random.default_rng(0)，percentile 5/95）。",
    ]
    L += [f"- ⚠️ {c}" for c in CAVEATS]
    L += [
        "", "## 1. 主结果与质检（现算）", "",
        "| 指标 | Arm A (v4.4) | Arm B (v4.7) | R39 (v4.8) |",
        "|---|---:|---:|---:|",
    ]
    rows = [
        ("Factuality (F)", "factuality", 4),
        ("Context Recall (CR)", "context_recall", 4),
        ("Groundedness (G)", "groundedness", 4),
        ("all_hit", "retrieval_hit", 4),
        ("retrieval_recall", "retrieval_recall", 4),
        ("平均 prompt 字符", "prompt_chars", 1),
        ("平均 total token", "total_tokens", 1),
        ("平均延迟 ms", "latency_ms", 1),
    ]
    for name, key, dig in rows:
        L.append(
            f"| {name} | {summaries['Arm A (v4.4)'][key]:.{dig}f} "
            f"| {summaries['Arm B (v4.7)'][key]:.{dig}f} "
            f"| {summaries['R39 (v4.8)'][key]:.{dig}f} |"
        )
    L += [
        f"| trunc | {qc['Arm A (v4.4)']['trunc']}/60 | {qc['Arm B (v4.7)']['trunc']}/60 | {qc['R39 (v4.8)']['trunc']}/60 |",
        f"| error / 空答 / 缺评 | {qc['Arm A (v4.4)']['err']} / {qc['Arm A (v4.4)']['empty_answer']} / {qc['Arm A (v4.4)']['missing_judge']} "
        f"| {qc['Arm B (v4.7)']['err']} / {qc['Arm B (v4.7)']['empty_answer']} / {qc['Arm B (v4.7)']['missing_judge']} "
        f"| {qc['R39 (v4.8)']['err']} / {qc['R39 (v4.8)']['empty_answer']} / {qc['R39 (v4.8)']['missing_judge']} |",
        f"| judge_samples | {summaries['Arm A (v4.4)']['judge_samples']} | {summaries['Arm B (v4.7)']['judge_samples']} | {summaries['R39 (v4.8)']['judge_samples']} |",
        "",
        "## 2. 上下文成本（离线现算自 ctx jsonl）", "",
        "| 项 | Arm A (v4.4) | Arm B (v4.7) | R39 (v4.8) |",
        "|---|---:|---:|---:|",
        f"| 平均纯正文字符 | {chars['Arm A (v4.4)']['avg_body_chars']:,.1f} | {chars['Arm B (v4.7)']['avg_body_chars']:,.1f} | {chars['R39 (v4.8)']['avg_body_chars']:,.1f} |",
        f"| 最大纯正文字符 | {chars['Arm A (v4.4)']['max_body_chars']:,.1f} | {chars['Arm B (v4.7)']['max_body_chars']:,.1f} | {chars['R39 (v4.8)']['max_body_chars']:,.1f} |",
        f"| 平均含目录/边界总字符 | {chars['Arm A (v4.4)']['avg_total_chars']:,.1f} | {chars['Arm B (v4.7)']['avg_total_chars']:,.1f} | {chars['R39 (v4.8)']['avg_total_chars']:,.1f} |",
        f"| 最大 effective_chars | {chars['Arm A (v4.4)']['max_effective_chars']:,.1f} | {chars['Arm B (v4.7)']['max_effective_chars']:,.1f} | {chars['R39 (v4.8)']['max_effective_chars']:,.1f} |",
        "",
        "## 3. 逐题配对检验（90% bootstrap CI / 5,000 次）", "",
        "### 3.1 主对照：R39 (v4.8) − Arm B (v4.7)（单变量 ctx 对照）", "",
        "| 指标 | Δ | 90% CI | 判定 |", "|---|---:|---:|---|",
        f"| F | {p_vs_b['dF']:+.4f} | {fmt_ci(p_vs_b['dF_ci90'])} | {p_vs_b['dF_verdict']} |",
        f"| CR | {p_vs_b['dCR']:+.4f} | {fmt_ci(p_vs_b['dCR_ci90'])} | {p_vs_b['dCR_verdict']} |",
        f"| G | {p_vs_b['dG']:+.4f} | {fmt_ci(p_vs_b['dG_ci90'])} | {p_vs_b['dG_verdict']} |",
        f"| prompt 字符 | {p_vs_b['dPromptChars']:+,.1f} | [{p_vs_b['dPromptChars_ci90'][0]:+,.1f}, {p_vs_b['dPromptChars_ci90'][1]:+,.1f}] | — |",
        f"| total token | {p_vs_b['dTokens']:+,.1f} ({p_vs_b['dTokens_pct']:+.1f}%) | [{p_vs_b['dTokens_ci90'][0]:+,.1f}, {p_vs_b['dTokens_ci90'][1]:+,.1f}] | — |",
        "",
        f"- 逐题 F（vs v4.7）：涨 {p_vs_b['win']} / 跌 {p_vs_b['lose']} / 平 {p_vs_b['tie']}。",
        "",
        "### 3.2 次对照：R39 (v4.8) − Arm A (v4.4)", "",
        "| 指标 | Δ | 90% CI | 判定 |", "|---|---:|---:|---|",
        f"| F | {p_vs_a['dF']:+.4f} | {fmt_ci(p_vs_a['dF_ci90'])} | {p_vs_a['dF_verdict']} |",
        f"| CR | {p_vs_a['dCR']:+.4f} | {fmt_ci(p_vs_a['dCR_ci90'])} | {p_vs_a['dCR_verdict']} |",
        f"| G | {p_vs_a['dG']:+.4f} | {fmt_ci(p_vs_a['dG_ci90'])} | {p_vs_a['dG_verdict']} |",
        f"| total token | {p_vs_a['dTokens']:+,.1f} ({p_vs_a['dTokens_pct']:+.1f}%) | [{p_vs_a['dTokens_ci90'][0]:+,.1f}, {p_vs_a['dTokens_ci90'][1]:+,.1f}] | — |",
        "",
        f"- 逐题 F（vs v4.4）：涨 {p_vs_a['win']} / 跌 {p_vs_a['lose']} / 平 {p_vs_a['tie']}。",
        "",
        "## 4. 定向追踪明细", "",
        "| qid | A(v4.4) F | B(v4.7) F | R39(v4.8) F | Δ(R39−B) | B CR → R39 CR | 观察说明 |",
        "|---|---:|---:|---:|---:|---|---|",
    ]
    for tq, note in TARGET_QIDS:
        am = maps["Arm A (v4.4)"][tq]["metrics"]
        bm = maps["Arm B (v4.7)"][tq]["metrics"]
        rm = maps["R39 (v4.8)"][tq]["metrics"]
        L.append(
            f"| {tq} | {am['factuality']:.3f} | {bm['factuality']:.3f} | {rm['factuality']:.3f} "
            f"| {rm['factuality'] - bm['factuality']:+.3f} | {bm['context_recall']:.2f} → {rm['context_recall']:.2f} | {note} |"
        )
    L.append("")

    RUN_DIR.mkdir(parents=True, exist_ok=True)
    (RUN_DIR / "paired_report.md").write_text("\n".join(L), encoding="utf-8")
    (RUN_DIR / "metrics.json").write_text(json.dumps({
        "data": paths,
        "probe": "runs/index/probe60_v2.jsonl",
        "qc": qc,
        "summaries": summaries,
        "ctx_chars": chars,
        "paired_v48_minus_v47": p_vs_b,
        "paired_v48_minus_v44": p_vs_a,
        "caveats": CAVEATS,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"-> {(RUN_DIR / 'paired_report.md').relative_to(ROOT)}")
    print(f"-> {(RUN_DIR / 'metrics.json').relative_to(ROOT)}")
    print(json.dumps({"qc": qc, "paired_v48_minus_v47": p_vs_b, "paired_v48_minus_v44": p_vs_a}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
