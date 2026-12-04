"""R38 收尾：Arm B − Arm A 配对复算（同题集 / 同尺子 / 实测 CR）。

只读主 run jsonl；若出现失败题，用同参数补跑的 *_retry.jsonl 合并为新 *_final.jsonl，
绝不覆盖主 run 或任何既有 jsonl。所有指标直接现算自 jsonl。

用法：
  .venv312/Scripts/python.exe src/r38_report.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import paired_report as pr  # noqa: E402

RUN_DIR = ROOT / "runs" / "38_p60v2_ab"
PROBE = ROOT / "runs" / "index" / "probe60_v2.jsonl"

ARMS = {
    "Arm A": {
        "label": "Arm A · v4.4 ctx + deep_v2",
        "main": RUN_DIR / "armA_v4_4_deepv2.jsonl",
        "retry": RUN_DIR / "armA_v4_4_deepv2_retry.jsonl",
        "final": RUN_DIR / "armA_v4_4_deepv2_final.jsonl",
        "ctx": ROOT / "data" / "cache" / "ctx_v4_4_p60v2.jsonl",
    },
    "Arm B": {
        "label": "Arm B · v4.7 compact struct + deep_v2_struct",
        "main": RUN_DIR / "armB_v4_7_struct.jsonl",
        "retry": RUN_DIR / "armB_v4_7_struct_retry.jsonl",
        "final": RUN_DIR / "armB_v4_7_struct_final.jsonl",
        "ctx": ROOT / "data" / "cache" / "ctx_v4_7_compact_struct_p60v2.jsonl",
    },
}

CAVEATS = [
    "Arm B 相对 Arm A 同时换了 ctx 与 Prompt（多变量），不可拆分归因",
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
    main = pr.load(arm["main"])
    retry = pr.load(arm["retry"]) if arm["retry"].exists() else {}
    if arm["final"].exists():
        recs = pr.load(arm["final"])
        path_label = arm["final"].relative_to(ROOT).as_posix()
    elif retry:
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
        if "v47_body_chars" in d:
            b = float(d["v47_body_chars"])
        else:
            b = sum(len(x["text"]) for x in items)
        body.append(b)
        t = float(d.get("v47_total_chars", sum(len(x["text"]) for x in items)))
        total.append(t)
        eff.append(sum(len(c) for c in r["contexts"]) + max(0, len(r["contexts"]) - 1))
        segs.append(len(items))
    avg = lambda xs: round(sum(xs) / len(xs), 1)
    return {
        "avg_body_chars": avg(body), "max_body_chars": max(body),
        "avg_total_chars": avg(total), "avg_effective_chars": avg(eff),
        "max_effective_chars": max(eff), "avg_segments": avg(segs),
    }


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

    def ci_for(k: str, key: str, kind: str = "metric") -> tuple[float, float]:
        if kind == "metric":
            xs = [(maps[k][q]["metrics"] or {})[key] for q in qids]
        elif kind == "usage":
            xs = [maps[k][q]["usage"][key] for q in qids]
        else:
            xs = [maps[k][q][key] for q in qids]
        return ci_mean(xs)

    ci = {
        "Arm A": {
            "F": ci_for("Arm A", "factuality"), "CR": ci_for("Arm A", "context_recall"),
            "G": ci_for("Arm A", "groundedness"), "all_hit": ci_for("Arm A", "retrieval_hit"),
            "retrieval_recall": ci_for("Arm A", "retrieval_recall"),
            "prompt_chars": ci_for("Arm A", "prompt_chars", "raw"),
            "total_tokens": ci_for("Arm A", "total_tokens", "usage"),
        },
        "Arm B": {
            "F": ci_for("Arm B", "factuality"), "CR": ci_for("Arm B", "context_recall"),
            "G": ci_for("Arm B", "groundedness"), "all_hit": ci_for("Arm B", "retrieval_hit"),
            "retrieval_recall": ci_for("Arm B", "retrieval_recall"),
            "prompt_chars": ci_for("Arm B", "prompt_chars", "raw"),
            "total_tokens": ci_for("Arm B", "total_tokens", "usage"),
        },
    }

    p = pr.paired(maps["Arm B"], maps["Arm A"], qids)  # Δ = Arm B − Arm A
    p["dF_verdict"] = verdict(p["dF_ci90"], p["dF"])
    p["dCR_verdict"] = verdict(p["dCR_ci90"], p["dCR"])
    d_g = np.array([maps["Arm B"][q]["metrics"]["groundedness"] - maps["Arm A"][q]["metrics"]["groundedness"] for q in qids])
    p["dG"] = round(float(d_g.mean()), 4)
    p["dG_ci90"] = ci_mean(d_g.tolist())
    p["dG_verdict"] = verdict(p["dG_ci90"], p["dG"])
    d_chars = np.array([maps["Arm B"][q]["prompt_chars"] - maps["Arm A"][q]["prompt_chars"] for q in qids])
    d_tok = np.array([maps["Arm B"][q]["usage"]["total_tokens"] - maps["Arm A"][q]["usage"]["total_tokens"] for q in qids])
    p["dPromptChars"] = round(float(d_chars.mean()), 1)
    p["dPromptChars_ci90"] = ci_mean(d_chars.tolist())
    p["dTokens"] = round(float(d_tok.mean()), 1)
    p["dTokens_ci90"] = ci_mean(d_tok.tolist())
    p["dTokens_pct"] = round(100.0 * d_tok.mean() / np.mean([maps["Arm A"][q]["usage"]["total_tokens"] for q in qids]), 1)

    L = [
        "# R38 双臂配对复算报告（probe60_v2 新 60 题，Arm A v4.4 vs Arm B v4.7）",
        "",
        f"- 题集：`runs/index/probe60_v2.jsonl`（60 题，与 probe60 交集 0）；配对按该顺序逐题对齐。",
        f"- 数据：Arm A `{paths['Arm A']}`；Arm B `{paths['Arm B']}`。",
        "- 作答 `gpt-6.1-sol`、`--max-tokens 1500 --escalation bypass`；评委 `gpt-6.1-sol`，F×3 / G×1 / CR×1，**双臂均实测 CR**。",
        "- 所有数字直接现算自 jsonl；90% CI = 5,000 次有放回 bootstrap（np.random.default_rng(0)，percentile 5/95）。",
    ]
    L += [f"- ⚠️ {c}" for c in CAVEATS]
    L += [
        "", "## 1. 主结果与质检（现算）", "",
        "| 指标 | Arm A | Arm B |", "|---|---:|---:|",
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
        L.append(f"| {name} | {summaries['Arm A'][key]:.{dig}f} | {summaries['Arm B'][key]:.{dig}f} |")
    L += [
        f"| trunc | {qc['Arm A']['trunc']}/60 | {qc['Arm B']['trunc']}/60 |",
        f"| error / 空答 / 缺评 | {qc['Arm A']['err']} / {qc['Arm A']['empty_answer']} / {qc['Arm A']['missing_judge']} "
        f"| {qc['Arm B']['err']} / {qc['Arm B']['empty_answer']} / {qc['Arm B']['missing_judge']} |",
        f"| judge_samples | {summaries['Arm A']['judge_samples']} | {summaries['Arm B']['judge_samples']} |",
        "",
        "## 2. 上下文成本（离线现算自 ctx jsonl）", "",
        "| 项 | Arm A | Arm B |", "|---|---:|---:|",
        f"| 平均纯正文字符 | {chars['Arm A']['avg_body_chars']:,.1f} | {chars['Arm B']['avg_body_chars']:,.1f} |",
        f"| 最大纯正文字符 | {chars['Arm A']['max_body_chars']:,.1f} | {chars['Arm B']['max_body_chars']:,.1f} |",
        f"| 平均含目录/边界总字符 | {chars['Arm A']['avg_total_chars']:,.1f} | {chars['Arm B']['avg_total_chars']:,.1f} |",
        f"| 平均 effective_chars | {chars['Arm A']['avg_effective_chars']:,.1f} | {chars['Arm B']['avg_effective_chars']:,.1f} |",
        f"| 最大 effective_chars | {chars['Arm A']['max_effective_chars']:,.1f} | {chars['Arm B']['max_effective_chars']:,.1f} |",
        "",
        "## 3. 逐题配对检验（Δ = Arm B − Arm A；90% bootstrap CI / 5,000 次）", "",
        "| 指标 | Δ | 90% CI | 判定 |", "|---|---:|---:|---|",
        f"| F | {p['dF']:+.4f} | {fmt_ci(p['dF_ci90'])} | {p['dF_verdict']} |",
        f"| CR | {p['dCR']:+.4f} | {fmt_ci(p['dCR_ci90'])} | {p['dCR_verdict']} |",
        f"| G | {p['dG']:+.4f} | {fmt_ci(p['dG_ci90'])} | {p['dG_verdict']} |",
        f"| prompt 字符 | {p['dPromptChars']:+,.1f} | [{p['dPromptChars_ci90'][0]:+,.1f}, {p['dPromptChars_ci90'][1]:+,.1f}] | — |",
        f"| total token | {p['dTokens']:+,.1f} ({p['dTokens_pct']:+.1f}%) | [{p['dTokens_ci90'][0]:+,.1f}, {p['dTokens_ci90'][1]:+,.1f}] | — |",
        "",
        f"- 逐题 F：涨 {p['win']} / 跌 {p['lose']} / 平 {p['tie']}。",
        f"- all_hit：Arm A {p['hit_base']}/60 vs Arm B {p['hit_main']}/60（B 独中 {p['hit_main_only']}、A 独中 {p['hit_base_only']}）。",
        "- 判定规则：CI 跨 0 → 无差异；CI 不跨 0 且 Δ>0 → 通过；CI 不跨 0 且 Δ<0 → 失败。",
        "",
        "## 4. 逐题明细", "",
        "| qid | A F | B F | ΔF | A CR | B CR | A hit | B hit | A chars | B chars |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for q in qids:
        a, b = maps["Arm A"][q], maps["Arm B"][q]
        am, bm = a["metrics"], b["metrics"]
        L.append(
            f"| {q} | {am['factuality']:.3f} | {bm['factuality']:.3f} | {bm['factuality']-am['factuality']:+.3f} "
            f"| {am['context_recall']:.3f} | {bm['context_recall']:.3f} "
            f"| {int(am['retrieval_hit']>0)} | {int(bm['retrieval_hit']>0)} | {a['prompt_chars']} | {b['prompt_chars']} |"
        )
    L.append("")

    (RUN_DIR / "paired_report.md").write_text("\n".join(L), encoding="utf-8")
    (RUN_DIR / "metrics.json").write_text(json.dumps({
        "data": {k: paths[k] for k in paths},
        "probe": "runs/index/probe60_v2.jsonl",
        "qc": qc,
        "summaries": summaries,
        "ci90": ci,
        "ctx_chars": chars,
        "paired_B_minus_A": p,
        "caveats": CAVEATS,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"-> {(RUN_DIR / 'paired_report.md').relative_to(ROOT)}")
    print(f"-> {(RUN_DIR / 'metrics.json').relative_to(ROOT)}")
    print(json.dumps({"qc": qc, "paired_B_minus_A": p}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
