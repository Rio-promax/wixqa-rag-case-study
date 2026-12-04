"""R36 收尾：合并主 run + 失败题补跑 -> final.jsonl，现算指标并输出 paired_report.md。

不覆盖任何既有 jsonl：主 run 原文件只读；补跑结果单独存放；本脚本只新写 final.jsonl。

用法：
  .venv312/Scripts/python.exe src/r36_report.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import paired_report as pr  # noqa: E402
from build_ctx_top5_25k import load_kb, load_jsonl, SHORT_ARTICLE_MAX  # noqa: E402

RUN_DIR = ROOT / "runs" / "36_v4_5_top5_25k_sol_p60"
MAIN = RUN_DIR / "v4_5_top5_25k_sol_deepv2.jsonl"
RETRY = RUN_DIR / "v4_5_top5_25k_retry25.jsonl"
FINAL = RUN_DIR / "v4_5_top5_25k_sol_deepv2_final.jsonl"
PROBE = ROOT / "runs" / "index" / "probe60.jsonl"
V44_CTX = ROOT / "data" / "cache" / "ctx_v4_4_p60.jsonl"
V45_CTX = ROOT / "data" / "cache" / "ctx_v4_5_top5_25k_p60.jsonl"
EW = ROOT / "data" / "raw" / "wixqa_expertwritten.jsonl"

BASES = {
    "R32-v4.4": ("runs/32_v4_4_p60/v4_4_deep_mt1500_sol.jsonl", ["F", "CR"]),
    "R14-4": ("runs/index/rejudge_gpt61sol/14_4_p60_sol_final.jsonl", ["F", "CR"]),
    "R35-sol-deepv2": ("runs/35_v5_sol_deepv2_p60/v5_sol_deepv2_mt1500_final.jsonl", ["F"]),
    "R30-deep": ("runs/30_v4_3_deep_prompt_p60/deep_p60_sol.jsonl", ["F"]),
    "R06-R0": ("runs/index/rejudge_gpt61sol/06_R0_p60_sol_final.jsonl", ["F"]),
}
CR_BASES = ("R32-v4.4", "R14-4")


def ci_mean(xs: list[float]) -> tuple[float, float]:
    d = np.asarray(xs, dtype=float)
    bs = d[np.random.default_rng(0).integers(0, len(d), (5000, len(d)))].mean(axis=1)
    return tuple(round(float(v), 4) for v in np.percentile(bs, [5, 95]))


def fmt_ci(ci) -> str:
    return "n/a" if ci is None else f"[{ci[0]:+.4f}, {ci[1]:+.4f}]"


def finalize() -> list[dict]:
    main = pr.load(MAIN)
    retry = pr.load(RETRY) if RETRY.exists() else {}
    qids = [r["qid"] for r in load_jsonl(PROBE)]
    assert len(qids) == 60 and len(main) == 60
    merged: list[dict] = []
    n_retry = 0
    for q in qids:
        r = retry.get(q) or main[q]
        if q in retry:
            n_retry += 1
        m = r.get("metrics") or {}
        assert not r.get("error"), f"{q}: 仍有 error={r['error']}"
        assert r.get("answer"), f"{q}: 无答案"
        for k in ("factuality", "context_recall", "groundedness"):
            assert m.get(k) is not None, f"{q}: 缺评 {k}"
        merged.append(r)
    with FINAL.open("w", encoding="utf-8") as fh:
        for r in merged:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"-> {FINAL.relative_to(ROOT)}（补跑替换 {n_retry} 题；主 run 原文件未改动）")
    return merged


def b_class_qids(kb: dict, qids: list[str]) -> list[str]:
    v44 = {r["qid"]: r for r in load_jsonl(V44_CTX)}
    ew = {f"expertwritten-{i:04d}": r for i, r in enumerate(load_jsonl(EW))}
    out: list[str] = []
    for q in qids:
        r = ew[q]
        gids = set(r["article_ids"])
        if any(
            it["article_id"] in gids
            and 0 < len(kb.get(it["article_id"], {}).get("body", "")) <= SHORT_ARTICLE_MAX
            for it in v44[q]["items"]
        ):
            out.append(q)
    return out


def full_covered(rec: dict, kb: dict, gids: set[str]) -> tuple[int, int]:
    fed = {c["article_id"]: c["text"] for c in rec.get("contexts", [])}
    cand = [a for a in gids if a in fed and 0 < len(kb.get(a, {}).get("body", "")) <= SHORT_ARTICLE_MAX]
    cov = sum(1 for a in cand if len(kb[a]["body"]) <= len(fed[a]) + 5)
    return cov, len(cand)


def main() -> None:
    recs = finalize()
    main_map = {r["qid"]: r for r in recs}
    kb = load_kb()
    probe_qids = [r["qid"] for r in load_jsonl(PROBE)]
    bqids = b_class_qids(kb, probe_qids)
    ew_rows = {f"expertwritten-{i:04d}": r for i, r in enumerate(load_jsonl(EW))}
    v44 = pr.load(ROOT / "runs" / "32_v4_4_p60" / "v4_4_deep_mt1500_sol.jsonl")  # CR 基线（实测，6.1 SOL 评委）
    r35 = pr.load(ROOT / "runs" / "35_v5_sol_deepv2_p60" / "v5_sol_deepv2_mt1500_final.jsonl")  # F 基线（同模型同 Prompt）
    v44_ctx_rows = {r["qid"]: r for r in load_jsonl(V44_CTX)}
    v45_ctx = {r["qid"]: r for r in load_jsonl(V45_CTX)}
    base_maps = {k: pr.load(ROOT / p) for k, (p, _) in BASES.items()}
    qids = [r["qid"] for r in recs]

    s = pr.summary(recs)
    F = [r["metrics"]["factuality"] for r in recs]
    CR = [r["metrics"]["context_recall"] for r in recs]
    G = [r["metrics"]["groundedness"] for r in recs]
    ci = {"F": ci_mean(F), "CR": ci_mean(CR), "G": ci_mean(G)}
    trunc = sum(1 for r in recs if r.get("truncated"))
    err = sum(1 for r in recs if r.get("error"))
    missing = sum(1 for r in recs if any(r["metrics"].get(k) is None for k in ("factuality", "context_recall", "groundedness")))

    L = [
        "# R36 逐题配对复算报告（v4.5 Top-5 + 25K 封顶 / gpt-6.1-sol + deep_v2）",
        "",
        "- 主 run：`runs/36_v4_5_top5_25k_sol_p60/v4_5_top5_25k_sol_deepv2_final.jsonl`"
        "（= 主结果 + 网络中断期间失败题的同参数补跑；原 jsonl 未覆盖）",
        "- 题集：`runs/index/probe60.jsonl`，60 题；F×3 / G×1 / CR×1，未加 `--skip-cr`。",
        "- 所有数字直接现算自 jsonl；90% CI = 5,000 次有放回 bootstrap（seed=0，percentile 5/95）。",
        "- **同族自评风险**：本轮作答与评委同为 `gpt-6.1-sol`，F/CR/G 绝对值含 self-preference 偏差，"
        "只作同尺子内部对照；跨模型结论须异构评委复核。",
        "",
        "## 1. 主结果（现算）",
        "",
        "| 指标 | 值 | 90% CI |",
        "|---|---:|---:|",
        f"| Factuality (F) | {s['factuality']:.4f} | [{ci['F'][0]:.4f}, {ci['F'][1]:.4f}] |",
        f"| Context Recall (CR) | {s['context_recall']:.4f} | [{ci['CR'][0]:.4f}, {ci['CR'][1]:.4f}] |",
        f"| Groundedness (G) | {s['groundedness']:.4f} | [{ci['G'][0]:.4f}, {ci['G'][1]:.4f}] |",
        f"| all_hit（retrieval_hit=1 题数） | {int(round(s['retrieval_hit']*60))}/60 | — |",
        f"| retrieval_recall | {s['retrieval_recall']:.4f} | — |",
        f"| trunc | {trunc}/60 | — |",
        f"| error / 缺评 | {err} / {missing} | — |",
        f"| 平均 prompt 字符 | {s['prompt_chars']:,.1f} | — |",
        f"| 平均 total token | {s['total_tokens']:,.1f} | — |",
        f"| 平均延迟 ms | {s['latency_ms']:,.1f} | — |",
        "",
        "## 2. 配对检验（逐题，Δ = R36 − 对照）",
        "",
        "| 对照 | ΔF | 90% CI | 判定 | ΔCR | 90% CI | 判定 | 涨/跌/平 |",
        "|---|---:|---:|---|---:|---:|---|---:|",
    ]
    paired_results: dict[str, dict] = {}
    for label, (path, axes) in BASES.items():
        p = pr.paired(main_map, base_maps[label], qids)
        paired_results[label] = p
        f_cell = f"{p['dF']:+.4f}"
        f_ci = fmt_ci(p["dF_ci90"])
        f_verdict = "不跨 0" if p["dF_ci90"][0] > 0 or p["dF_ci90"][1] < 0 else "跨 0"
        if p["dCR"] is not None:
            cr_cell, cr_ci = f"{p['dCR']:+.4f}", fmt_ci(p["dCR_ci90"])
            cr_verdict = "不跨 0" if p["dCR_ci90"][0] > 0 or p["dCR_ci90"][1] < 0 else "跨 0"
        else:
            cr_cell, cr_ci, cr_verdict = "n/a", "n/a", "该基线 CR 不可配对（含 null）"
        L.append(
            f"| {label} | {f_cell} | {f_ci} | {f_verdict} | {cr_cell} | {cr_ci} | {cr_verdict} | "
            f"{p['win']}/{p['lose']}/{p['tie']} |"
        )
    L += [
        "",
        f"- **CR 突破 90%**：{'是' if s['context_recall'] >= 0.90 else '否'}，实测 {s['context_recall']:.4f}"
        f"（90% CI [{ci['CR'][0]:.4f}, {ci['CR'][1]:.4f}]）；"
        + "；".join(
            f"vs {k} ΔCR {paired_results[k]['dCR']:+.4f} {fmt_ci(paired_results[k]['dCR_ci90'])}"
            for k in CR_BASES
        ) + "。",
        "",
        "## 3. B 类 19 题（v4.4 金标短文 ≤2,500 字且进 Top-10）",
        "",
        "- 题级金标全文覆盖（该题所有金标短文均全文入选）：v4.4 "
        f"{sum(1 for q in bqids if (lambda c: c[0] == c[1])(full_covered(v44[q], kb, set(ew_rows[q]['article_ids']))))}"
        f"/{len(bqids)} → R36 "
        f"{sum(1 for q in bqids if (lambda c: c[0] == c[1])(full_covered(main_map[q], kb, set(ew_rows[q]['article_ids']))))}"
        f"/{len(bqids)}（按 build 脚本同一口径）",
        "",
        "- F 基线取 R35（同 `gpt-6.1-sol` + `deep_v2`，唯一变量为 ctx；R35 的 CR 为 null）；"
        "CR 基线取 R32（v4.4 ctx 上实测 CR、同为 6.1 SOL 评委；作答模型不同但 CR 只取决于喂入材料）。",
        "",
        "| qid | 金标短文数 | v44 全文覆盖 | R36 全文覆盖 | R35 F (v44 ctx) | R36 F | ΔF | R32 CR (v44 ctx) | R36 CR | ΔCR | v44 字符 | R36 字符 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    bdetail: list[tuple] = []
    for q in bqids:
        gids = set(ew_rows[q]["article_ids"])
        cv, nv = full_covered(v44[q], kb, gids), full_covered(main_map[q], kb, gids)
        f0, f1 = r35[q]["metrics"]["factuality"], main_map[q]["metrics"]["factuality"]
        c0, c1 = v44[q]["metrics"]["context_recall"], main_map[q]["metrics"]["context_recall"]
        ch0 = v44_ctx_rows[q]["diag"]["total_chars"]
        ch1 = v45_ctx[q]["diag"]["v45_total_chars"]
        bdetail.append((q, f0, f1, c0, c1))
        L.append(
            f"| {q} | {nv[1]} | {cv[0]}/{cv[1]} | {nv[0]}/{nv[1]} | {f0:.3f} | {f1:.3f} | {f1-f0:+.3f} | "
            f"{c0:.3f} | {c1:.3f} | {c1-c0:+.3f} | {ch0:,} | {ch1:,} |"
        )
    bf0 = [x[1] for x in bdetail]
    bf1 = [x[2] for x in bdetail]
    bc0 = [x[3] for x in bdetail]
    bc1 = [x[4] for x in bdetail]
    L += [
        f"| **均值（n={len(bdetail)}）** | — | — | — | {np.mean(bf0):.3f} | {np.mean(bf1):.3f} | "
        f"{np.mean(bf1)-np.mean(bf0):+.3f} | {np.mean(bc0):.3f} | {np.mean(bc1):.3f} | "
        f"{np.mean(bc1)-np.mean(bc0):+.3f} | — | — |",
        "",
        "- B 类 ΔF 90% CI " + fmt_ci(ci_mean([a - b for a, b in zip(bf1, bf0)]))
        + "；B 类 ΔCR 90% CI " + fmt_ci(ci_mean([a - b for a, b in zip(bc1, bc0)])) + "。",
        "",
        "## 4. 平均输入 token / 字符增量",
        "",
        "| 对照 | Δtoken | Δ字符 |",
        "|---|---:|---:|",
    ]
    for label in ("R35-sol-deepv2", "R32-v4.4", "R30-deep"):
        b = base_maps[label]
        dt = s["total_tokens"] - pr.summary(list(b.values()))["total_tokens"]
        dc = s["prompt_chars"] - pr.summary(list(b.values()))["prompt_chars"]
        L.append(f"| {label} | {dt:+,.1f} | {dc:+,.1f} |")
    L += ["", "> 说明：R36 与 R35 的唯一自变量是上下文（`ctx_v4_4` 11.3K → `ctx_v4_5` Top5+25K）；"
          "R32/R30 的 prompt 模式不同，只作量级参考。", ""]

    (RUN_DIR / "paired_report.md").write_text("\n".join(L), encoding="utf-8")
    (RUN_DIR / "metrics.json").write_text(
        json.dumps({"main": s, "ci90": ci, "paired": paired_results}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"-> {(RUN_DIR / 'paired_report.md').relative_to(ROOT)}")
    print(json.dumps({"main": s, "ci90": ci, "paired": paired_results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
