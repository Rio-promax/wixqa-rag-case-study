"""R46 · holdout80 一次性最终盲测报告（全部数字从 jsonl 现算，0 调参）。

输出：runs/46_holdout80_final/{paired_report.md,metrics.json}
统计：配对 bootstrap 5000 次，seed=0，90% percentile CI；AUROC 同 seed。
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

RUN = C.RUNS_DIR / "46_holdout80_final"
QFILE = RUN / "holdout80_qwen38.jsonl"
ARMC = RUN / "jev_armC_holdout80.jsonl"
HOLDOUT = C.RUNS_DIR / "index/holdout80.jsonl"
R0 = C.RUNS_DIR / "06_R0_rebaseline/r0_ew200.jsonl"
CTX = C.DATA_DIR / "cache/ctx_v4_7_compact_struct_holdout80.jsonl"
N_BOOT, SEED, TAU = 5000, 0, 0.4167


def load(p: Path) -> dict[str, dict]:
    return {r["qid"]: r for r in (json.loads(l) for l in p.open(encoding="utf-8") if l.strip())}


def mean(xs: list[float]) -> float:
    return float(np.mean(xs)) if xs else float("nan")


def auc(score: list[float], y: list[int]) -> float:
    n = len(y)
    pos, neg = sum(y), n - sum(y)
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


def boot_mean(xs: list[float]) -> tuple[float, float, float]:
    x = np.asarray(xs, float)
    rng = np.random.default_rng(SEED)
    vals = x[rng.integers(0, len(x), (N_BOOT, len(x)))].mean(axis=1)
    return float(x.mean()), *map(float, np.percentile(vals, [5, 95]))


def boot_delta(a: list[float], b: list[float]) -> tuple[float, float, float]:
    d = np.asarray(a, float) - np.asarray(b, float)
    rng = np.random.default_rng(SEED)
    vals = d[rng.integers(0, len(d), (N_BOOT, len(d)))].mean(axis=1)
    return float(d.mean()), *map(float, np.percentile(vals, [5, 95]))


def boot_auc(score: list[float], y: list[int]) -> tuple[float, float, float]:
    point = auc(score, y)
    s, yy = np.asarray(score, float), np.asarray(y, int)
    rng = np.random.default_rng(SEED)
    vals = []
    for _ in range(N_BOOT):
        idx = rng.integers(0, len(yy), len(yy))
        v = auc(s[idx].tolist(), yy[idx].tolist())
        if v == v:
            vals.append(v)
    lo, hi = map(float, np.percentile(vals, [5, 95]))
    return point, lo, hi


def counts(a: list[float], b: list[float], eps: float = 1e-9) -> tuple[int, int, int]:
    up = sum(1 for x, y in zip(a, b) if x > y + eps)
    dn = sum(1 for x, y in zip(a, b) if x < y - eps)
    return up, dn, len(a) - up - dn


def verdict(delta: float, lo: float, hi: float) -> str:
    if lo > 0 or hi < 0:
        return "通过" if delta > 0 else "失败"
    return "无差异（CI 跨 0）"


def f4(v: Any) -> str:
    return "n/a" if v is None or (isinstance(v, float) and v != v) else f"{v:.4f}"


def validate() -> tuple[list[str], dict[str, Any]]:
    qrows = load(HOLDOUT)
    qids = [r["qid"] for r in qrows.values()]
    main, armc, r0 = load(QFILE), load(ARMC), load(R0)
    errs: list[str] = []

    def ck(cond: bool, msg: str) -> None:
        if not cond:
            errs.append(msg)

    ck(len(qids) == 80, f"holdout80 题数={len(qids)}")
    for name, data in (("main", main), ("armC", armc)):
        ck(set(data) == set(qids), f"{name} qid 与 holdout80 不一致：缺 {sorted(set(qids)-set(data))[:3]} 多 {sorted(set(data)-set(qids))[:3]}")
    ck(len(r0) == 200 and set(qids) <= set(r0), "06-R0 覆盖不全")
    for q in qids:
        rec = main.get(q, {})
        m = rec.get("metrics") or {}
        ck(not rec.get("error"), f"{q}: error={rec.get('error')}")
        ck(bool(str(rec.get("answer") or "").strip()), f"{q}: answer 为空")
        ck(rec.get("judge_model") == "qwen3.8-flash" and rec.get("judge_samples") == 3
           and rec.get("judge_g_samples") == 3 and not rec.get("judge_skip_cr"),
           f"{q}: 评委字段不符 {rec.get('judge_model')}/{rec.get('judge_samples')}/{rec.get('judge_g_samples')}/{rec.get('judge_skip_cr')}")
        for key in ("factuality", "context_recall", "groundedness"):
            ck(m.get(key) is not None, f"{q}: 缺评 {key}")
            ck("judge_error" not in str(m.get(key + "_reason", "")), f"{q}: {key} judge_error")
        ar = armc.get(q, {})
        ck(ar.get("overall_readiness") is not None, f"{q}: ArmC readiness 缺失")
        ck(ar.get("tau") == TAU and ar.get("obey_redline") is False, f"{q}: ArmC τ/红线字段不符")
        s = 1 - max(0.0, min(3.0, float(ar.get("overall_readiness") or 0))) / 3
        ck(abs(float(ar.get("score_only")) - s) < 1e-6, f"{q}: score_only 与 readiness 不一致")
        ck(bool(ar.get("auto_send")) == (s <= TAU + 1e-12), f"{q}: auto_send 与 τ 不一致")

    ctxrows = load(CTX) if CTX.exists() else {}
    if ctxrows:
        ck(set(ctxrows) == set(qids), "ctx 文件 qid 与 holdout80 不一致")
        eff = [sum(len(t) for t in r["contexts"]) + max(0, len(r["contexts"]) - 1) for r in ctxrows.values()]
        bodies = [int((r.get("diag") or {}).get("v47_body_chars", 0)) for r in ctxrows.values()]
        ck(max(bodies) <= 20000, f"ctx 正文超 20K: max={max(bodies)}")
        ck(max(eff) <= 22000, f"ctx effective 超 22K: max={max(eff)}")
    else:
        eff, bodies = [], []
    if errs:
        raise SystemExit("R46_REPORT_ABORT: " + "; ".join(errs[:10]))
    return qids, {
        "n": {"main": len(main), "armC": len(armc), "holdout": len(qids), "r0": len(r0)},
        "ctx": {"max_body_chars": max(bodies, default=None), "max_effective_chars": max(eff, default=None),
                "avg_effective_chars": mean(eff) if eff else None, "n_over_22k": sum(1 for x in eff if x > 22000)},
        "qc": {
            "err": sum(1 for q in qids if main[q].get("error")),
            "empty_answer": sum(1 for q in qids if not str(main[q].get("answer") or "").strip()),
            "missing_judge": sum(1 for q in qids if any((main[q]["metrics"] or {}).get(k) is None for k in ("factuality", "context_recall", "groundedness"))),
            "judge_error": sum(1 for q in qids if "judge_error" in str((main[q]["metrics"] or {}).get("factuality_reason", ""))),
            "trunc": sum(1 for q in qids if main[q].get("truncated")),
            "avg_prompt_chars": mean([main[q]["prompt_chars"] for q in qids]),
            "avg_total_tokens": mean([main[q]["usage"]["total_tokens"] for q in qids]),
            "avg_latency_ms": mean([main[q]["latency_ms"]["total"] for q in qids]),
            "judge_tokens": {
                "in": sum((main[q].get("judge_usage") or {}).get("prompt_tokens", 0) for q in qids),
                "out": sum((main[q].get("judge_usage") or {}).get("completion_tokens", 0) for q in qids),
            },
        },
    }


def main() -> None:
    qids, audit = validate()
    main_recs, armc_recs, r0_recs = load(QFILE), load(ARMC), load(R0)
    out: dict[str, Any] = {
        "n": 80, "bootstrap": {"n": N_BOOT, "seed": SEED, "ci": "90% percentile"},
        "tau_frozen": TAU, "audit": audit,
        "main": {}, "paired_vs_r0": {}, "armC": {},
    }
    L = [
        "# R46 · 剩余 80 题一次性最终盲测（holdout80）",
        "",
        "- 题集：`runs/index/holdout80.jsonl`（200 − probe60 − probe60_v2，n=80；与两批 qid 交集均为 0，全部在 06-R0 200 题内）。",
        "- 主线冻结配置：R38 Arm B 的 `v4.7_compact_struct` ctx（纯正文 ≤20,000 / effective ≤22,000）+ `deep_v2_struct` Prompt + `gpt-6.1-sol` 作答（`--max-tokens 1500 --escalation bypass`）。",
        "- 主验收评委：`qwen3.8-flash` **F×3 / G×3 / CR×1（实测）**；06-R0 同为 `qwen3.8-flash`×3，按 qid 切同 80 题配对。",
        "- 附加 Arm C：R42 Arm C 前置 JEV 每题 1 次；**取消全部硬红线**，`score_only = 1 - overall_readiness/3`，冻结 τ = **0.4167**；τ 未看盲测结果调整。",
        "- 所有数字从 jsonl 现算；配对/AUROC bootstrap 5,000 次，`np.random.default_rng(0)`，90% percentile CI。",
        "",
        "## 0. 跑前/跑后校验",
        "",
        f"- 题数：main {audit['n']['main']}/80、Arm C {audit['n']['armC']}/80；评委字段 `qwen3.8-flash` F=3/G=3/CR=1；无 error、空答、缺评、`judge_error`。",
        f"- 上下文硬关卡：max 正文 {audit['ctx']['max_body_chars']:,} ≤ 20,000；max effective {audit['ctx']['max_effective_chars']:,} ≤ 22,000；超限 {audit['ctx']['n_over_22k']} 题。",
        f"- trunc {audit['qc']['trunc']}；avg prompt_chars {audit['qc']['avg_prompt_chars']:,.1f}；judge token in/out {audit['qc']['judge_tokens']['in']:,}/{audit['qc']['judge_tokens']['out']:,}。",
        "",
        "## 1. 主线纯 RAG（80 题）",
        "",
        "| 指标 | 值 | 90% CI |",
        "|---|---:|---|",
    ]
    metrics = {
        "factuality": [main_recs[q]["metrics"]["factuality"] for q in qids],
        "groundedness": [main_recs[q]["metrics"]["groundedness"] for q in qids],
        "context_recall": [main_recs[q]["metrics"]["context_recall"] for q in qids],
        "retrieval_hit": [main_recs[q]["metrics"]["retrieval_hit"] for q in qids],
        "retrieval_recall": [main_recs[q]["metrics"]["retrieval_recall"] for q in qids],
    }
    for name, key in (("Factuality (F)", "factuality"), ("Groundedness (G)", "groundedness"),
                      ("Context Recall (CR)", "context_recall"), ("all_hit", "retrieval_hit"),
                      ("retrieval_recall", "retrieval_recall")):
        xs = metrics[key]
        p, lo, hi = boot_mean(xs)
        out["main"][key] = {"mean": p, "ci90": [lo, hi]}
        L.append(f"| {name} | {p:.4f} | [{lo:.4f}, {hi:.4f}] |")
    L += [
        f"| avg total tokens | {audit['qc']['avg_total_tokens']:,.1f} | — |",
        f"| avg latency ms | {audit['qc']['avg_latency_ms']:,.1f} | — |",
        "",
        "## 2. 同尺子配对：终版 − 06-R0（同 80 题）",
        "",
        "| 指标 | 终版 | 06-R0 | Δ | 90% CI | 涨/跌/平 | 判定 |",
        "|---|---:|---:|---:|---|---|---|",
    ]
    for key in ("factuality", "groundedness", "context_recall"):
        a = metrics[key]
        b = [r0_recs[q]["metrics"][key] for q in qids]
        d, lo, hi = boot_delta(a, b)
        up, dn, tie = counts(a, b)
        out["paired_vs_r0"][key] = {"final": mean(a), "r0": mean(b), "delta": d,
                                    "ci90": [lo, hi], "up_down_tie": [up, dn, tie], "verdict": verdict(d, lo, hi)}
        L.append(f"| {key} | {mean(a):.4f} | {mean(b):.4f} | {d:+.4f} | [{lo:+.4f}, {hi:+.4f}] | {up}/{dn}/{tie} | {verdict(d, lo, hi)} |")

    F = metrics["factuality"]
    score = [float(armc_recs[q]["score_only"]) for q in qids]
    flags = [bool(armc_recs[q]["auto_send"]) for q in qids]
    y07 = [1 if f < 0.7 else 0 for f in F]
    y05 = [1 if f < 0.5 else 0 for f in F]
    a07, l07, h07 = boot_auc(score, y07)
    a05, l05, h05 = boot_auc(score, y05)
    auto_f = [f for f, fl in zip(F, flags) if fl]
    esc_f = [f for f, fl in zip(F, flags) if not fl]
    low_q = [q for q, f in zip(qids, F) if f < 0.7]
    sev_q = [q for q, f in zip(qids, F) if f < 0.5]
    leak_low = [q for q, f, fl in zip(qids, F, flags) if f < 0.7 and fl]
    leak_sev = [q for q, f, fl in zip(qids, F, flags) if f < 0.5 and fl]
    armc_stats = {
        "risk_definition": "score_only = 1 - clamp(overall_readiness,0,3)/3; no hard redlines; auto iff score <= 0.4167",
        "tau": TAU,
        "AUROC_F<0.7": {"value": a07, "ci90": [l07, h07], "n_positive": sum(y07)},
        "AUROC_F<0.5": {"value": a05, "ci90": [l05, h05], "n_positive": sum(y05)},
        "n_auto": len(auto_f), "coverage": len(auto_f) / len(qids),
        "F@Auto": mean(auto_f) if auto_f else None,
        "delta_F@Auto": (mean(auto_f) - mean(F)) if auto_f else None,
        "F@Escalate": mean(esc_f) if esc_f else None,
        "low_n": len(low_q), "low_intercept_n": len(low_q) - len(leak_low),
        "low_intercept_rate": 1 - len(leak_low) / len(low_q) if low_q else None,
        "severe_n": len(sev_q), "severe_intercept_n": len(sev_q) - len(leak_sev),
        "severe_intercept_rate": 1 - len(leak_sev) / len(sev_q) if sev_q else None,
        "severe_leaked_qids": leak_sev,
        "low_leaked_qids": leak_low,
        "cost_jev_tokens": sum(int((r.get("usage") or {}).get("input_tokens") or 0) for r in armc_recs.values()),
        "cost_jev_usd": sum(float(r.get("cost_usd") or 0) for r in armc_recs.values()),
    }
    out["armC"] = armc_stats
    L += [
        "",
        "## 3. 附加 Arm C 前置路由（τ=0.4167 冻结 OOF，取消硬红线）",
        "",
        f"- 风险分 `score_only = 1 - overall_readiness/3`；`AUTO_SEND iff score <= {TAU}`；无 product/account 硬红线。",
        f"- AUROC(F<0.7) = **{f4(a07)}** [{f4(l07)}, {f4(h07)}]（正类 {sum(y07)}/80）；AUROC(F<0.5) = **{f4(a05)}** [{f4(l05)}, {f4(h05)}]（正类 {sum(y05)}/80）。",
        f"- 实际 Coverage = **{len(auto_f)}/80 ({len(auto_f)/80:.1%})**；F@Auto = **{f4(mean(auto_f) if auto_f else None)}**；ΔF@Auto = {f4(mean(auto_f)-mean(F) if auto_f else None)}；F@Escalate = {f4(mean(esc_f) if esc_f else None)}。",
        f"- F<0.7 拦截 **{len(low_q)-len(leak_low)}/{len(low_q)}**（{f4(armc_stats['low_intercept_rate'])}）；F<0.5 拦截 **{len(sev_q)-len(leak_sev)}/{len(sev_q)}**（{f4(armc_stats['severe_intercept_rate'])}）。",
        f"- 严重漏放 qid（F<0.5 仍放行）：{', '.join(leak_sev) if leak_sev else '—'}。",
        "",
        "| qid | F | readiness | score_only | auto_send |",
        "|---|---:|---:|---:|---|",
    ]
    for q in sorted(leak_sev, key=lambda x: F[qids.index(x)]):
        L.append(f"| {q} | {F[qids.index(q)]:.4f} | {armc_recs[q]['overall_readiness']} | {score[qids.index(q)]:.4f} | 是 |")

    L += [
        "",
        "## 4. 封板说明",
        "",
        "- 80 题只跑一次；本报告为无偏验收记录，不因结果回头改 Prompt / ctx / 评委 / τ。",
        "- Arm C 为冻结 OOF 阈值的事后盲测观测，不作为主线配置的组成部分。",
        "- 基线 06-R0 与主线的 F/G 两侧同为 `qwen3.8-flash`×3，CR 两侧均为原记录实测值。",
        "",
    ]
    (RUN / "metrics.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (RUN / "paired_report.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))
    print(f"\nREPORT_OK -> {RUN}")


if __name__ == "__main__":
    main()
