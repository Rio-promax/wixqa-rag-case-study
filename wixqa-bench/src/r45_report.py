"""R45 · 120 题异构评委复核 + Arm C 连续分阈值重标定（只从 jsonl 现算，0 新 API 调用）。

用法（相对 wixqa-bench/）：
  .venv312/Scripts/python.exe src/r45_report.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import config as C  # noqa: E402

RUN = C.RUNS_DIR / "45_hetero_rejudge_qwen38_120"
SRC = {
    "probe60": (C.RUNS_DIR / "37_v4_6_struct_25k_sol_p60/v4_6_struct_25k_sol.jsonl",
                RUN / "r37_p60_qwen38.jsonl"),
    "probe60_v2": (C.RUNS_DIR / "38_p60v2_ab/armB_v4_7_struct_final.jsonl",
                   RUN / "r38b_p60v2_qwen38.jsonl"),
}
R0_FILE = C.RUNS_DIR / "06_R0_rebaseline/r0_ew200.jsonl"
ARMC_FILE = C.RUNS_DIR / "42_jev_routing_v2_120/jev_armC_pre_120.jsonl"
N_BOOT, SEED, COVERAGES = 5000, 0, (0.75, 0.80, 0.85)


def load(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.open(encoding="utf-8") if l.strip()]


def mean(v: list[float]) -> float:
    return sum(v) / len(v) if v else float("nan")


def auc(score: list[float], y: list[int]) -> float:
    """Mann-Whitney U，ties 取平均秩；y=1 为风险正类（低分题）。"""
    n = len(y)
    pos = sum(y)
    neg = n - pos
    if not pos or not neg:
        return float("nan")
    order = sorted(range(n), key=lambda i: score[i])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and score[order[j + 1]] == score[order[i]]:
            j += 1
        r = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = r
        i = j + 1
    u = sum(ranks[i] for i in range(n) if y[i]) - pos * (pos + 1) / 2.0
    return u / (pos * neg)


def boot_delta_ci(a: list[float], b: list[float], n_boot: int = N_BOOT, seed: int = SEED):
    """配对 bootstrap：Δ = mean(a-b)，90% CI。"""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = a - b
    point = float(d.mean())
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(d), (n_boot, len(d)))
    vals = d[idx].mean(axis=1)
    lo, hi = np.percentile(vals, [5, 95])
    return point, float(lo), float(hi)


def boot_auc_ci(score: list[float], y: list[int], n_boot: int = N_BOOT, seed: int = SEED):
    point = auc(score, y)
    rng = np.random.default_rng(seed)
    ss, yy = np.asarray(score, float), np.asarray(y, int)
    vals = []
    for _ in range(n_boot):
        idx = rng.integers(0, len(yy), len(yy))
        v = auc(ss[idx].tolist(), yy[idx].tolist())
        if v == v:
            vals.append(v)
    lo, hi = np.percentile(np.asarray(vals), [5, 95])
    return point, float(lo), float(hi)


def fmt(v: float | None, d: int = 4) -> str:
    return "n/a" if v is None or v != v else f"{v:.{d}f}"


def counts(new: list[float], old: list[float], eps: float = 1e-9):
    up = sum(1 for a, b in zip(new, old) if a > b + eps)
    dn = sum(1 for a, b in zip(new, old) if a < b - eps)
    return up, dn, len(new) - up - dn


def validate_and_build() -> tuple[list[dict], dict[str, Any]]:
    rows: list[dict] = []
    audit: dict[str, Any] = {"sources": {}, "errors": []}
    for split, (src_p, new_p) in SRC.items():
        src, new = load(src_p), load(new_p)
        sm, nm = {r["qid"]: r for r in src}, {r["qid"]: r for r in new}
        if len(src) != 60 or len(new) != 60 or set(sm) != set(nm):
            audit["errors"].append(f"{split}: 题数/qid 不匹配")
        for q in sm:
            r, o = nm[q], sm[q]
            m = r.get("metrics") or {}
            om = o.get("metrics") or {}
            if r.get("judge_model") != "qwen3.8-flash" or r.get("judge_samples") != 3 or r.get("judge_g_samples") != 1:
                audit["errors"].append(f"{split}:{q} 评委字段不符")
            if not r.get("judge_skip_cr") or m.get("context_recall") != om.get("context_recall"):
                audit["errors"].append(f"{split}:{q} CR 未保留或 skip-cr 标记缺失")
            for k in ("factuality", "groundedness"):
                if m.get(k) is None:
                    audit["errors"].append(f"{split}:{q} {k} 缺评")
                if "judge_error" in str(m.get(k + "_reason", "")):
                    audit["errors"].append(f"{split}:{q} {k} judge_error")
            if r.get("error"):
                audit["errors"].append(f"{split}:{q} error={r['error']}")
            rows.append({
                "qid": q, "split": split,
                "F_new": m["factuality"], "G_new": m["groundedness"],
                "CR_new": m["context_recall"],
                "F_self": om["factuality"], "G_self": om["groundedness"], "CR_self": om["context_recall"],
                "risk": None,
            })
        audit["sources"][split] = {
            "n_src": len(src), "n_new": len(new),
            "judge_models": sorted({r.get("judge_model") for r in new}),
            "judge_samples": sorted({r.get("judge_samples") for r in new}),
            "g_samples": sorted({r.get("judge_g_samples") for r in new}),
            "skip_cr": sorted({r.get("judge_skip_cr") for r in new}),
            "judge_tokens": {
                "in": sum((r.get("judge_usage") or {}).get("prompt_tokens", 0) for r in new),
                "out": sum((r.get("judge_usage") or {}).get("completion_tokens", 0) for r in new),
            },
        }
    r0 = {r["qid"]: r for r in load(R0_FILE)}
    armc = {r["qid"]: r for r in load(ARMC_FILE)}
    if len(r0) != 200 or len(armc) != 120:
        audit["errors"].append("R0/ArmC 缓存题数异常")
    for r in rows:
        q = r["qid"]
        if q not in r0 or q not in armc:
            audit["errors"].append(f"{q} 不在 R0/ArmC")
            continue
        m0 = r0[q].get("metrics") or {}
        for k in ("factuality", "groundedness", "context_recall"):
            if m0.get(k) is None:
                audit["errors"].append(f"{q} R0 {k} 缺失")
        r["F_r0"], r["G_r0"], r["CR_r0"] = m0["factuality"], m0["groundedness"], m0["context_recall"]
        v = armc[q].get("overall_readiness")
        r["risk"] = 1.0 - max(0.0, min(3.0, float(v))) / 3.0
    if audit["errors"]:
        raise SystemExit("REPORT_ABORT: " + "; ".join(audit["errors"][:10]))
    return rows, audit


def cohort(rows: list[dict], name: str) -> list[dict]:
    return rows if name == "all" else [r for r in rows if r["split"] == name]


def pair_stats(rows: list[dict], ka: str, kb: str) -> dict[str, Any]:
    a, b = [r[ka] for r in rows], [r[kb] for r in rows]
    p, lo, hi = boot_delta_ci(a, b)
    return {"n": len(rows), "mean_a": mean(a), "mean_b": mean(b), "delta": p,
            "ci90": [lo, hi], "up_down_tie": counts(a, b)}


def quality_stats(rows: list[dict], flags: list[bool]) -> dict[str, Any]:
    auto = [r for r, f in zip(rows, flags) if f]
    esc = [r for r, f in zip(rows, flags) if not f]
    low = [r for r in rows if r["F_new"] < 0.7]
    sev = [r for r in rows if r["F_new"] < 0.5]
    hi = [r for r in rows if r["F_new"] >= 0.85]
    aq = {r["qid"] for r in auto}
    return {
        "n_auto": len(auto), "coverage": len(auto) / len(rows),
        "F@Auto": mean([r["F_new"] for r in auto]),
        "delta_F@Auto": mean([r["F_new"] for r in auto]) - mean([r["F_new"] for r in rows]),
        "F@Escalate": mean([r["F_new"] for r in esc]),
        "low_intercept_recall": sum(r["qid"] not in aq for r in low) / len(low) if low else None,
        "severe_intercept_recall": sum(r["qid"] not in aq for r in sev) / len(sev) if sev else None,
        "severe_leaked_qids": sorted(r["qid"] for r in sev if r["qid"] in aq),
        "high_false_block_rate": sum(r["qid"] not in aq for r in hi) / len(hi) if hi else None,
        "low_intercept_n": sum(r["qid"] not in aq for r in low),
        "severe_intercept_n": sum(r["qid"] not in aq for r in sev),
        "low_n": len(low), "severe_n": len(sev),
    }


def rank_flags(rows: list[dict], coverage: float) -> tuple[float, list[bool]]:
    n = len(rows)
    k = int(round(coverage * n))
    order = sorted(range(n), key=lambda i: (rows[i]["risk"], rows[i]["qid"]))
    flags = [False] * n
    for i in order[:k]:
        flags[i] = True
    return rows[order[k - 1]]["risk"], flags


def write_report() -> None:
    rows, audit = validate_and_build()
    names = ("all", "probe60", "probe60_v2")
    out: dict[str, Any] = {
        "n": len(rows), "bootstrap": {"n": N_BOOT, "seed": SEED, "ci": "90% percentile"},
        "audit": audit, "comparison1": {}, "comparison2": {}, "cr": {},
        "armC": {"risk_definition": "1 - overall_readiness/3 (clamp 0..3); larger = more block; no hard redlines",
                 "full": {}, "oof_two_way": {}},
    }
    L = ["# R45 · 120 题异构评委复核 + 前置 Arm C 连续分阈值重标定", "",
         "全部数字从 jsonl 现算；5000 次配对 bootstrap，seed=0，90% CI。", "",
         "## 0. 输入与校验", "",
         f"- 题集：probe60 60 + probe60_v2 60 = **{len(rows)}**，qid 交集 0；两份重评文件均 60/60、无 error、无空评、无 judge_error。",
         "- 异构尺子：`qwen3.8-flash` F×3 / G×1 / CR 跳过并复用原值；原同族尺子 `gpt-6.1-sol` F×3。",
         "- 06-R0：`r0_ew200.jsonl`（200 题，`qwen3.8-flash` ×3），按 qid 切出同样 120 题作对照 2。",
         "- Arm C：`jev_armC_pre_120.jsonl` 只读复用，**0 次新 JEV/LLM 调用**；标签换成异构真实 F。", ""]

    L += ["## 1. 对照 1 · 异构 vs 同族自评（同一批模型回答）", "",
          "| 题集 | n | F 异构 | F 自评 | ΔF | 90% CI | G 异构 | G 自评 | ΔG | 90% CI |",
          "|---|---:|---:|---:|---:|---|---:|---:|---:|---|"]
    for nm in names:
        rr = cohort(rows, nm)
        f = pair_stats(rr, "F_new", "F_self")
        g = pair_stats(rr, "G_new", "G_self")
        out["comparison1"][nm] = {"F": f, "G": g}
        L.append(f"| {nm} | {len(rr)} | {fmt(f['mean_a'])} | {fmt(f['mean_b'])} | {fmt(f['delta'])} | "
                 f"[{fmt(f['ci90'][0])},{fmt(f['ci90'][1])}] | {fmt(g['mean_a'])} | {fmt(g['mean_b'])} | "
                 f"{fmt(g['delta'])} | [{fmt(g['ci90'][0])},{fmt(g['ci90'][1])}] |")
    L += ["", "Δ = 异构 − 自评；同族自评 F 只作偏差参照，不作对外水位。", ""]

    L += ["## 2. 对照 2 · 同异构尺子下的净增益（终版 vs 06-R0）", "",
          "| 题集 | n | F 终版 | F R0 | ΔF | 90% CI | 涨/跌/平 | G 终版 | G R0 | ΔG | 90% CI | 涨/跌/平 |",
          "|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---|---|"]
    for nm in names:
        rr = cohort(rows, nm)
        f = pair_stats(rr, "F_new", "F_r0")
        g = pair_stats(rr, "G_new", "G_r0")
        out["comparison2"][nm] = {"F": f, "G": g}
        fu, fd, ft = f["up_down_tie"]
        gu, gd, gt = g["up_down_tie"]
        L.append(f"| {nm} | {len(rr)} | {fmt(f['mean_a'])} | {fmt(f['mean_b'])} | {fmt(f['delta'])} | "
                 f"[{fmt(f['ci90'][0])},{fmt(f['ci90'][1])}] | {fu}/{fd}/{ft} | {fmt(g['mean_a'])} | "
                 f"{fmt(g['mean_b'])} | {fmt(g['delta'])} | [{fmt(g['ci90'][0])},{fmt(g['ci90'][1])}] | {gu}/{gd}/{gt} |")
    L += ["", "注：F 两侧同为 `qwen3.8-flash`×3；R0 的 G 多数为 ×3，而本轮按命令 `--g-samples 1`，",
          "故 ΔG 是同评委模型、不同采样次数下的参考值，不作严格同次数净增益宣称。", ""]

    L += ["## 3. Context Recall（原值保留，不参与自评偏差讨论）", "",
          "CR 复用 `gpt-6.1-sol` 实测（不涉及模型回答，无自评风险）。", "",
          "| 题集 | n | CR 终版（复用） | CR 06-R0（原记录） |",
          "|---|---:|---:|---:|"]
    for nm in names:
        rr = cohort(rows, nm)
        c = mean([r["CR_new"] for r in rr])
        c0 = mean([r["CR_r0"] for r in rr])
        out["cr"][nm] = {"n": len(rr), "CR_final_reused": c, "CR_r0": c0}
        L.append(f"| {nm} | {len(rr)} | {fmt(c)} | {fmt(c0)} |")
    L.append("")

    y07 = [1 if r["F_new"] < 0.7 else 0 for r in rows]
    y05 = [1 if r["F_new"] < 0.5 else 0 for r in rows]
    score = [r["risk"] for r in rows]
    a07, lo07, hi07 = boot_auc_ci(score, y07)
    a05, lo05, hi05 = boot_auc_ci(score, y05)
    c07, c05 = (lo07, hi07), (lo05, hi05)
    out["armC"]["ranking"] = {
        "AUROC_F<0.7": a07, "CI90": c07, "AUROC_F<0.5": a05, "CI90_05": c05,
        "n_F<0.7": sum(y07), "n_F<0.5": sum(y05),
    }
    L += ["## 4. Arm C 前置连续分重标定（无硬红线）", "",
          "风险分 `score_only = 1 - overall_readiness/3`（越大越该拦）；取消 `product_editor_match` / `requires_account_or_human_action` 等所有硬红线。", "",
          f"- AUROC(F<0.7) = **{fmt(a07)}** [{fmt(c07[0])},{fmt(c07[1])}]，正类 {sum(y07)}/120",
          f"- AUROC(F<0.5) = **{fmt(a05)}** [{fmt(c05[0])},{fmt(c05[1])}]，正类 {sum(y05)}/120", "",
          "| 全量 Coverage | τ | 实际放行 | F@Auto | ΔF@Auto | F<0.7 拦截 | F<0.5 拦截 | 严重漏放 qid |",
          "|---:|---:|---:|---:|---:|---:|---:|---|"]
    for cov in COVERAGES:
        tau, flags = rank_flags(rows, cov)
        st = quality_stats(rows, flags)
        out["armC"]["full"][str(cov)] = {"tau": tau, **st}
        L.append(f"| {cov:.0%} | {fmt(tau, 4)} | {st['n_auto']}/120 ({st['coverage']:.1%}) | "
                 f"{fmt(st['F@Auto'])} | {fmt(st['delta_F@Auto'])} | "
                 f"{st['low_intercept_n']}/{st['low_n']} | {st['severe_intercept_n']}/{st['severe_n']} | "
                 f"{', '.join(q.replace('expertwritten-', '') for q in st['severe_leaked_qids']) or '—'} |")
    L += ["", "### 双向跨集折外验证（train 定 τ → test 应用）", "",
          "| 目标 Coverage | 方向 | τ(train) | test 实际放行 | F@Auto | F<0.7 拦截 | F<0.5 拦截 | 偏差 |",
          "|---:|---|---:|---:|---:|---:|---:|---:|"]
    for cov in COVERAGES:
        out["armC"]["oof_two_way"][str(cov)] = {}
        for tr, te in (("probe60", "probe60_v2"), ("probe60_v2", "probe60")):
            trs, tes = cohort(rows, tr), cohort(rows, te)
            k = int(round(cov * len(trs)))
            order = sorted(trs, key=lambda r: (r["risk"], r["qid"]))
            tau = order[k - 1]["risk"]
            flags = [r["risk"] <= tau for r in tes]
            st = quality_stats(tes, flags)
            dev = st["coverage"] - cov
            out["armC"]["oof_two_way"][str(cov)][f"{tr}->{te}"] = {"tau": tau, "deviation": dev, **st}
            L.append(f"| {cov:.0%} | {tr}→{te} | {fmt(tau, 4)} | {st['n_auto']}/60 ({st['coverage']:.1%}) | "
                     f"{fmt(st['F@Auto'])} | {st['low_intercept_n']}/{st['low_n']} | "
                     f"{st['severe_intercept_n']}/{st['severe_n']} | {dev:+.1%} |")
    L += ["", "注：test 实际放行由 `risk <= τ(train)` 决定，可能因风险分并列或分布漂移偏离目标；",
          "全量表按 test 内排序取前 k 题，放行率恒等于目标。", ""]

    (RUN / "metrics.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    (RUN / "paired_report.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))
    print(f"\nREPORT_OK -> {RUN}")


if __name__ == "__main__":
    write_report()
