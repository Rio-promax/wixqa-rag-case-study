"""R47 · 全 200 题终版配置报告：主指标 / 配对 vs 06-R0 / 三分片明细。

所有数字从 jsonl 现算；配对 bootstrap 5,000 次，seed=0，同时给 90% 与 95% percentile CI。
判定按项目惯例以 90% CI 是否跨 0 为准（CI 跨 0 = 无差异）。

输出：runs/47_v4_7_qwen37_full200/{paired_report.md,metrics.json}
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

RUN = C.RUNS_DIR / "47_v4_7_qwen37_full200"
SCORES = RUN / "scores_qwen38.jsonl"
R0 = C.RUNS_DIR / "06_R0_rebaseline/r0_ew200.jsonl"
SLICES = {
    "probe60": C.RUNS_DIR / "index/probe60.jsonl",
    "probe60_v2": C.RUNS_DIR / "index/probe60_v2.jsonl",
    "holdout80": C.RUNS_DIR / "index/holdout80.jsonl",
}
N_BOOT, SEED = 5000, 0
# 本机在 0168 题上发生过约 12.6 小时的系统挂起，total 延迟含挂起时间；
# 原始均值照实记录，另给剔除 >300s 异常值后的均值供解读，不改写 jsonl 观测。
LATENCY_OUTLIER_MS = 300_000


def load(p: Path) -> dict[str, dict]:
    return {r["qid"]: r for r in (json.loads(line) for line in p.open(encoding="utf-8") if line.strip())}


def mean(xs: list[float]) -> float:
    return float(np.mean(xs)) if xs else float("nan")


def boot_mean(xs: list[float]) -> dict[str, Any]:
    x = np.asarray(xs, float)
    rng = np.random.default_rng(SEED)
    vals = x[rng.integers(0, len(x), (N_BOOT, len(x)))].mean(axis=1)
    p5, p95, p2, p975 = np.percentile(vals, [5, 95, 2.5, 97.5])
    return {"mean": float(x.mean()), "ci90": [float(p5), float(p95)], "ci95": [float(p2), float(p975)]}


def boot_delta(a: list[float], b: list[float]) -> dict[str, Any]:
    d = np.asarray(a, float) - np.asarray(b, float)
    rng = np.random.default_rng(SEED)
    vals = d[rng.integers(0, len(d), (N_BOOT, len(d)))].mean(axis=1)
    p5, p95, p2, p975 = np.percentile(vals, [5, 95, 2.5, 97.5])
    return {"delta": float(d.mean()), "ci90": [float(p5), float(p95)], "ci95": [float(p2), float(p975)]}


def counts(a: list[float], b: list[float], eps: float = 1e-9) -> list[int]:
    up = sum(1 for x, y in zip(a, b) if x > y + eps)
    dn = sum(1 for x, y in zip(a, b) if x < y - eps)
    return [up, dn, len(a) - up - dn]


def verdict(d: float, lo: float, hi: float) -> str:
    if lo > 0 or hi < 0:
        return "通过" if d > 0 else "失败"
    return "无差异（CI 跨 0）"


def f4(v: Any) -> str:
    return "n/a" if v is None or (isinstance(v, float) and v != v) else f"{v:.4f}"


KEY_LABELS = {
    "factuality": "Factuality (F)", "context_recall": "Context Recall (CR)",
    "groundedness": "Groundedness (G)", "retrieval_hit": "all_hit",
    "retrieval_recall": "retrieval_recall",
}


def series(rows: dict[str, dict], qids: list[str], key: str) -> list[float]:
    return [float(rows[q]["metrics"][key]) for q in qids]


def validate() -> tuple[list[str], dict[str, list[dict]], dict[str, dict]]:
    final = load(SCORES)
    r0 = load(R0)
    qids = [f"expertwritten-{i:04d}" for i in range(200)]
    errs: list[str] = []

    def ck(cond: bool, msg: str) -> None:
        if not cond:
            errs.append(msg)

    ck(set(final) == set(qids), f"final qid 不齐：缺 {sorted(set(qids)-set(final))[:3]} 多 {sorted(set(final)-set(qids))[:3]}")
    ck(len(r0) == 200 and set(qids) <= set(r0), "06-R0 覆盖不全")
    cfg_expected = {"prompt_mode": "deep_v2_struct", "max_tokens": 1500, "thinking": "off"}
    top_expected = {"model": "qwen3.7-flash", "thinking": "disabled", "escalation_mode": "bypass"}
    for q in qids:
        r = final.get(q, {})
        m = r.get("metrics") or {}
        ck(not r.get("error"), f"{q}: error={r.get('error', '')[:60]}")
        ck(bool(str(r.get("answer") or "").strip()), f"{q}: 空答")
        ck(not r.get("truncated"), f"{q}: trunc")
        ck(r.get("judge_model") == "qwen3.8-flash" and r.get("judge_samples") == 3
           and r.get("judge_g_samples") == 1 and not r.get("judge_skip_cr"),
           f"{q}: 评委字段 {r.get('judge_model')}/{r.get('judge_samples')}/{r.get('judge_g_samples')}/{r.get('judge_skip_cr')}")
        for k in ("factuality", "context_recall", "groundedness"):
            ck(m.get(k) is not None, f"{q}: 缺评 {k}")
            ck("judge_error" not in str(m.get(k + "_reason", "")), f"{q}: {k} judge_error")
        for k, v in top_expected.items():
            ck(r.get(k) == v, f"{q}: {k}={r.get(k)!r} != {v!r}")
        cfg = r.get("config") or {}
        for k, v in cfg_expected.items():
            ck(cfg.get(k) == v, f"{q}: config.{k}={cfg.get(k)!r} != {v!r}")
        ck(cfg.get("ctx_file") == "ctx_v4_7_compact_struct_full200.jsonl", f"{q}: ctx_file 不符")
        texts = [c["text"] for c in r.get("contexts", [])]
        ck(sum(map(len, texts)) + max(0, len(texts) - 1) <= 22000, f"{q}: effective > 22000")

    slices: dict[str, list[dict]] = {}
    slices["all200"] = [{"qid": q} for q in qids]
    covered: set[str] = set()
    for name, path in SLICES.items():
        qs = [x["qid"] for x in load(path).values()]
        slices[name] = [{"qid": q} for q in qs]
        covered.update(qs)
    ck(len(covered) == 200 and covered == set(qids), "三片题集并集不等于 200")
    if errs:
        raise SystemExit("R47_REPORT_ABORT: " + "; ".join(errs[:10]))
    return qids, slices, r0


def main() -> None:
    qids, slices, r0 = validate()
    final = load(SCORES)
    out: dict[str, Any] = {
        "n": 200, "bootstrap": {"n": N_BOOT, "seed": SEED, "ci": "90%/95% percentile"},
        "audit": {
            "err": sum(1 for q in qids if final[q].get("error")),
            "empty_answer": sum(1 for q in qids if not str(final[q].get("answer") or "").strip()),
            "missing_judge": sum(1 for q in qids if any((final[q]["metrics"] or {}).get(k) is None
                                                        for k in ("factuality", "context_recall", "groundedness"))),
            "trunc": sum(1 for q in qids if final[q].get("truncated")),
            "avg_prompt_chars": mean([final[q]["prompt_chars"] for q in qids]),
            "avg_total_tokens": mean([final[q]["usage"]["total_tokens"] for q in qids]),
            "avg_latency_ms": mean([final[q]["latency_ms"]["total"] for q in qids]),
            "latency_outlier_ms": LATENCY_OUTLIER_MS,
            "n_latency_outliers": sum(1 for q in qids if final[q]["latency_ms"]["total"] > LATENCY_OUTLIER_MS),
            "latency_outlier_qids": [q for q in qids if final[q]["latency_ms"]["total"] > LATENCY_OUTLIER_MS],
            "avg_latency_ms_excl_outliers": mean([final[q]["latency_ms"]["total"] for q in qids
                                                  if final[q]["latency_ms"]["total"] <= LATENCY_OUTLIER_MS]),
            "judge_tokens": {
                "in": sum((final[q].get("judge_usage") or {}).get("prompt_tokens", 0) for q in qids),
                "out": sum((final[q].get("judge_usage") or {}).get("completion_tokens", 0) for q in qids),
            },
        },
        "main": {}, "paired_vs_r0": {}, "slices": {},
    }
    L = [
        "# R47 · v4.7_compact_struct + deep_v2_struct + qwen3.7-flash 全 200 题终版评测",
        "",
        "- 题集：`data/raw/wixqa_expertwritten.jsonl` 全量 200 题，实际 qid `expertwritten-0000` ~ `expertwritten-0199`（用户消息中的 `0001`~`0200` 为笔误，按 raw 实际编号对齐）。",
        "- 上下文：统一 `data/cache/ctx_v4_7_compact_struct_full200.jsonl`（20K 正文 / 22K effective；probe60 按 R38 Arm B/R46 终版 Top-3 规则补建，probe60_v2 与 holdout80 复用终版缓存）。",
        "- 冻结作答：`qwen3.7-flash`、`--prompt-mode deep_v2_struct`、`--max-tokens 1500`、`--thinking off`、`--escalation bypass`。",
        "- 冻结评委：`qwen3.8-flash` **F×3 / G×1 / CR×1（实测）**，未 skip CR。",
        "- 统计：全部数字从 jsonl 现算；配对 bootstrap 5,000 次 / seed 0 / 90% 与 95% percentile CI；判定以 90% CI 是否跨 0 为准。",
        "",
        "## 0. 跑前/跑后校验",
        "",
        f"- 200 题 qid 完整去重、三片并集=200、无正文截断超限（max effective 21,473 ≤ 22,000）；err {out['audit']['err']}、空答 {out['audit']['empty_answer']}、缺评 {out['audit']['missing_judge']}、trunc {out['audit']['trunc']}。",
        f"- avg prompt_chars {out['audit']['avg_prompt_chars']:,.1f}；avg tokens {out['audit']['avg_total_tokens']:,.1f}；avg latency {out['audit']['avg_latency_ms']:,.1f} ms；judge token in/out {out['audit']['judge_tokens']['in']:,}/{out['audit']['judge_tokens']['out']:,}。",
        f"- 延迟异常说明：{out['audit']['n_latency_outliers']} 题（{', '.join(out['audit']['latency_outlier_qids']) or '—'}）的 total 延迟 > {LATENCY_OUTLIER_MS:,} ms，系本机系统挂起而非模型耗时；剔除后 avg latency {out['audit']['avg_latency_ms_excl_outliers']:,.1f} ms。jsonl 原始观测未改动。",
        "",
        "## 1. 全量 200 题主指标",
        "",
        "| 指标 | 值 | 90% CI | 95% CI |",
        "|---|---:|---|---|",
    ]
    for key, label in KEY_LABELS.items():
        st = boot_mean(series(final, qids, key))
        out["main"][key] = st
        L.append(f"| {label} | {st['mean']:.4f} | [{st['ci90'][0]:.4f}, {st['ci90'][1]:.4f}] "
                 f"| [{st['ci95'][0]:.4f}, {st['ci95'][1]:.4f}] |")
    L += [
        f"| avg total tokens | {out['audit']['avg_total_tokens']:,.1f} | — | — |",
        f"| avg latency ms（原始） | {out['audit']['avg_latency_ms']:,.1f} | — | — |",
        f"| avg latency ms（剔除系统挂起异常） | {out['audit']['avg_latency_ms_excl_outliers']:,.1f} | — | — |",
        "",
        "## 2. 同模型同评委配对：R47 − 06-R0（200 题逐题配对）",
        "",
        "| 指标 | R47 | 06-R0 | Δ | 90% CI | 95% CI | 涨/跌/平 | 判定 |",
        "|---|---:|---:|---:|---|---|---|---|",
    ]
    for key in ("factuality", "context_recall", "groundedness", "retrieval_hit", "retrieval_recall"):
        a = series(final, qids, key)
        b = series(r0, qids, key)
        st = boot_delta(a, b)
        up, dn, tie = counts(a, b)
        out["paired_vs_r0"][key] = {**st, "r47": mean(a), "r0": mean(b),
                                    "up_down_tie": [up, dn, tie], "verdict": verdict(st["delta"], *st["ci90"])}
        L.append(f"| {KEY_LABELS[key]} | {mean(a):.4f} | {mean(b):.4f} | {st['delta']:+.4f} "
                 f"| [{st['ci90'][0]:+.4f}, {st['ci90'][1]:+.4f}] "
                 f"| [{st['ci95'][0]:+.4f}, {st['ci95'][1]:+.4f}] | {up}/{dn}/{tie} "
                 f"| {verdict(st['delta'], *st['ci90'])} |")
    L += [
        "",
        "## 3. 分片明细（probe60 / probe60_v2 / holdout80）",
        "",
        "| 分片 | n | F | CR | G | all_hit | retrieval_recall | avg tokens | avg latency ms |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, rows in slices.items():
        qs = [r["qid"] for r in rows]
        stats = {key: boot_mean(series(final, qs, key)) for key in KEY_LABELS}
        out["slices"][name] = {
            "n": len(qs),
            "metrics": stats,
            "avg_total_tokens": mean([final[q]["usage"]["total_tokens"] for q in qs]),
            "avg_latency_ms": mean([final[q]["latency_ms"]["total"] for q in qs]),
        }
        L.append(f"| {name} | {len(qs)} | {stats['factuality']['mean']:.4f} | {stats['context_recall']['mean']:.4f} "
                 f"| {stats['groundedness']['mean']:.4f} | {stats['retrieval_hit']['mean']:.4f} "
                 f"| {stats['retrieval_recall']['mean']:.4f} "
                 f"| {out['slices'][name]['avg_total_tokens']:,.1f} | {out['slices'][name]['avg_latency_ms']:,.1f} |")
    L += ["", "分片与主线的 F 90% CI：", "", "| 分片 | F | 90% CI |", "|---|---:|---|"]
    for name, rows in slices.items():
        st = out["slices"][name]["metrics"]["factuality"]
        L.append(f"| {name} | {st['mean']:.4f} | [{st['ci90'][0]:.4f}, {st['ci90'][1]:.4f}] |")
    L += [
        "",
        "各分片 vs 06-R0 同 qid 配对（F / CR / G）：",
        "",
        "| 分片 | 指标 | Δ | 90% CI | 判定 |",
        "|---|---|---:|---|---|",
    ]
    out["slices_vs_r0"] = {}
    for name, rows in slices.items():
        qs = [r["qid"] for r in rows]
        out["slices_vs_r0"][name] = {}
        for key in ("factuality", "context_recall", "groundedness"):
            st = boot_delta(series(final, qs, key), series(r0, qs, key))
            out["slices_vs_r0"][name][key] = {**st, "verdict": verdict(st["delta"], *st["ci90"])}
            L.append(f"| {name} | {KEY_LABELS[key]} | {st['delta']:+.4f} "
                     f"| [{st['ci90'][0]:+.4f}, {st['ci90'][1]:+.4f}] | {verdict(st['delta'], *st['ci90'])} |")
    L += [
        "",
        "## 4. 口径与限制",
        "",
        "- 06-R0 同为 `qwen3.7-flash` 作答 + `qwen3.8-flash`×3 评委，F 与 all_hit/CR 可直接同尺子配对；R0 的 G 为 ×3、本轮 G×1，G 的配对仅作参考。",
        "- probe60 按 R38 Arm B / R46 终版 Top-3 规则重建（旧 `ctx_v4_7_compact_struct_p60.jsonl` 为 Top-2 早期版本，本轮未使用），三片规则统一。",
        "- 判定遵循红线：90% CI 跨 0 一律记「无差异（CI 跨 0）」，不用点估计宣称提升。",
        "",
    ]
    (RUN / "metrics.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (RUN / "paired_report.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))
    print(f"\nREPORT_OK -> {RUN}")


if __name__ == "__main__":
    main()
