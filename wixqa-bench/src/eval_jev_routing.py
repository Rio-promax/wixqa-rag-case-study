"""WixQA-Bench v5 Stage 2：JEV 题级证据充分性判别与路由；不生成任何回复文本。

用法（相对 wixqa-bench/）：
  python src/eval_jev_routing.py --smoke          # 1 题长文本冒烟
  python src/eval_jev_routing.py --run            # 全量 60 题，落盘路由 jsonl
  python src/eval_jev_routing.py --report         # 按 qid 对齐，生成 markdown 报告

复用 src/jev_client.py::jev_decide，不改该文件；DNS 失败时在进程内映射到
104.21.9.222，Host / SNI / TLS 校验仍使用原域名。
"""
from __future__ import annotations

import argparse
import json
import socket
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from jev_client import _extract_noul_prob, jev_decide  # noqa: E402

CTX_PATH = ROOT / "data/cache/ctx_v4_4_p60.jsonl"
R32_PATH = ROOT / "runs/32_v4_4_p60/v4_4_deep_mt1500_sol.jsonl"
STAGE1_PATH = ROOT / "runs/33_v5_sol_direct_p60/v5_sol_deep_mt1500.jsonl"
JEV_PATH = ROOT / "runs/33_v5_sol_direct_p60/jev_routing_p60.jsonl"
REPORT_PATH = ROOT / "runs/33_v5_sol_direct_p60/jev_alignment_report.md"

JEV_HOST = "jevtypesafeai.com"
JEV_IP = "104.21.9.222"

QUESTIONS: dict[str, dict[str, Any]] = {
    "is_sufficient": {
        "type": "noul",
        "instructions": (
            "Does the retrieved context match the exact Wix product or editor asked in the question "
            "and provide complete, actionable UI paths, steps, and conditions covering ALL parts "
            "of the customer's question?"
        ),
    },
    "is_partial_missing_branch": {
        "type": "noul",
        "instructions": (
            "Does the retrieved context cover the main workflow or primary answer, while missing "
            "a secondary sub-question, branch, product variant, or edge condition?"
        ),
    },
    "is_insufficient_hard_case": {
        "type": "noul",
        "instructions": (
            "Is the retrieved context missing the matching product/editor document or missing core "
            "actionable steps, making it impossible to answer the question reliably without guessing?"
        ),
    },
}

KEYS = ("is_sufficient", "is_partial_missing_branch", "is_insufficient_hard_case")
TAUS = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8]


def install_dns_fallback() -> None:
    """仅在本进程内，getaddrinfo 失败时把 JEV 域名映射到给定 IP。"""
    original = socket.getaddrinfo

    def patched(host: Any, port: Any, *args: Any, **kwargs: Any) -> Any:
        try:
            return original(host, port, *args, **kwargs)
        except socket.gaierror as exc:
            if isinstance(host, str) and host.lower() == JEV_HOST:
                return original(JEV_IP, port, *args, **kwargs)
            raise exc

    socket.getaddrinfo = patched


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_ctx() -> list[dict]:
    return load_jsonl(CTX_PATH)


def question_map() -> dict[str, str]:
    return {r["qid"]: r["question"] for r in load_jsonl(R32_PATH)}


def extract_probs(raw: dict) -> dict[str, float | None]:
    answers = raw.get("answers") or raw.get("results") or raw
    out: dict[str, float | None] = {}
    for key in KEYS:
        item = answers.get(key) if isinstance(answers, dict) else None
        if item is None and isinstance(raw, dict):
            item = raw.get(key)
        out[key] = _extract_noul_prob(item)
    return out


def route(probs: dict[str, float | None], tau: float) -> tuple[str, str]:
    p_suff = probs["is_sufficient"]
    if p_suff is None:
        return "UNKNOWN", "UNKNOWN"
    if p_suff >= tau:
        return "AUTO_ANSWER", "NONE"
    partial = probs["is_partial_missing_branch"] or 0.0
    hard = probs["is_insufficient_hard_case"] or 0.0
    if partial >= hard:
        return "ESCALATE_TO_HUMAN", "PARTIAL_MISSING_BRANCH"
    return "ESCALATE_TO_HUMAN", "INSUFFICIENT_HARD_CASE"


def call_once(qid: str, question: str, contexts: list[str]) -> dict:
    state = {"question": question, "context": "\n".join(contexts)}
    raw = jev_decide(state, QUESTIONS, timeout=120)
    probs = extract_probs(raw)
    r, reason = route(probs, 0.5)
    return {
        "qid": qid,
        "question": question,
        "n_contexts": len(contexts),
        "context_chars": len(state["context"]),
        **probs,
        "route@0.5": r,
        "escalation_reason@0.5": reason,
        "jev_raw": raw,
    }


def smoke() -> None:
    install_dns_fallback()
    ctx = load_ctx()
    qmap = question_map()
    rec = max(ctx, key=lambda x: sum(len(c) for c in x["contexts"]))
    out = call_once(rec["qid"], qmap[rec["qid"]], rec["contexts"])
    print(json.dumps({k: v for k, v in out.items() if k != "jev_raw"}, ensure_ascii=False, indent=2))
    print("raw keys:", list(out["jev_raw"].keys()))
    print("raw sample:", json.dumps(out["jev_raw"], ensure_ascii=False)[:600])
    missing = [k for k in KEYS if out[k] is None]
    if missing:
        raise SystemExit("SMOKE_FAIL: 缺失 noul 概率 " + ",".join(missing))


def run_all() -> None:
    install_dns_fallback()
    ctx = load_ctx()
    qmap = question_map()
    JEV_PATH.parent.mkdir(parents=True, exist_ok=True)
    done: set[str] = set()
    if JEV_PATH.exists():
        done = {r["qid"] for r in load_jsonl(JEV_PATH)}
        print(f"[resume] 已有 {len(done)} 题，跳过")
    mode = "a" if done else "w"
    with JEV_PATH.open(mode, encoding="utf-8") as fh:
        for i, rec in enumerate(ctx, 1):
            if rec["qid"] in done:
                continue
            out = call_once(rec["qid"], qmap[rec["qid"]], rec["contexts"])
            fh.write(json.dumps(out, ensure_ascii=False) + "\n")
            fh.flush()
            print(
                f"[{i}/{len(ctx)}] {rec['qid']} chars={out['context_chars']} "
                f"p_suff={out['is_sufficient']} route={out['route@0.5']} "
                f"reason={out['escalation_reason@0.5']}",
                flush=True,
            )
    print(f"-> {JEV_PATH} n={len(load_jsonl(JEV_PATH))}")


# ---------------- 报告统计（不依赖 scipy） ----------------

def ranks(xs: list[float]) -> list[float]:
    n = len(xs)
    order = sorted(range(n), key=lambda i: xs[i])
    out = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and xs[j + 1] == xs[i]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            out[order[k]] = avg
        i = j + 1
    return out


def pearson(x: list[float], y: list[float]) -> float | None:
    n = len(x)
    if n < 2:
        return None
    mx, my = sum(x) / n, sum(y) / n
    dx = [a - mx for a in x]
    dy = [b - my for b in y]
    den = (sum(a * a for a in dx) * sum(b * b for b in dy)) ** 0.5
    return sum(a * b for a, b in zip(dx, dy)) / den if den else None


def spearman(x: list[float], y: list[float]) -> float | None:
    return pearson(ranks(x), ranks(y))


def auc(score: list[float], label: list[int]) -> float | None:
    """score 越大越判为正类；ties 记 0.5。"""
    n1, n0 = sum(label), len(label) - sum(label)
    if n1 == 0 or n0 == 0:
        return None
    r = ranks(score)
    s = sum(r[i] for i, y in enumerate(label) if y == 1)
    return (s - n1 * (n1 + 1) / 2.0) / (n1 * n0)


def fnum(v: float | None, digits: int = 3) -> str:
    return "n/a" if v is None else f"{v:.{digits}f}"


def report() -> None:
    stage1 = {r["qid"]: r for r in load_jsonl(STAGE1_PATH)}
    r32 = {r["qid"]: r for r in load_jsonl(R32_PATH)}
    jev = load_jsonl(JEV_PATH)
    qids = [r["qid"] for r in jev]
    rows = []
    for j in jev:
        s, b = stage1.get(j["qid"], {}), r32.get(j["qid"], {})
        rows.append(
            {
                "qid": j["qid"],
                "F": (s.get("metrics") or {}).get("factuality"),
                "G": (s.get("metrics") or {}).get("groundedness"),
                "CR": (b.get("metrics") or {}).get("context_recall"),
                "p_suff": j["is_sufficient"],
                "p_partial": j["is_partial_missing_branch"],
                "p_hard": j["is_insufficient_hard_case"],
                "route": j["route@0.5"],
                "reason": j["escalation_reason@0.5"],
                "f_reason": (s.get("metrics") or {}).get("factuality_reason", ""),
                "cr_reason": (b.get("metrics") or {}).get("context_recall_reason", ""),
            }
        )

    L = [
        "# 33 · JEV 证据充分性路由对齐报告（probe60）",
        "",
        "- 阶段 1：`runs/33_v5_sol_direct_p60/v5_sol_deep_mt1500.jsonl`（作答/评委均 gpt-6.1-sol，同族自评风险）",
        "- 阶段 2：`runs/33_v5_sol_direct_p60/jev_routing_p60.jsonl`（每题 1 次 JEV，无文本生成）",
        "- CR 来源：R32 `runs/32_v4_4_p60/v4_4_deep_mt1500_sol.jsonl`；阶段 1 用 `--skip-cr`，其 CR 为 null",
        "- 路由默认 τ=0.5；AUROC 约定：低分为正类，判别分数用 `-p_sufficient`（即 JEV 分数越低越判低分）",
        "",
        "## 1. 逐题对齐总表（τ=0.5）",
        "",
        "| qid | F(阶段1) | G(阶段1) | CR(R32) | p_sufficient | p_partial | p_hard | route | escalation_reason |",
        "|---|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    for r in rows:
        L.append(
            f"| {r['qid']} | {fnum(r['F'])} | {fnum(r['G'])} | {fnum(r['CR'])} | "
            f"{fnum(r['p_suff'])} | {fnum(r['p_partial'])} | {fnum(r['p_hard'])} | "
            f"{r['route']} | {r['reason']} |"
        )

    pairs = [(r, r["F"]) for r in rows if r["F"] is not None and r["p_suff"] is not None]
    crpairs = [(r, r["CR"]) for r in rows if r["CR"] is not None and r["p_suff"] is not None]
    ps = [r["p_suff"] for r, _ in pairs]
    fs = [v for _, v in pairs]
    psc = [r["p_suff"] for r, _ in crpairs]
    crs = [v for _, v in crpairs]
    low_f = [(r["p_suff"], 1 if r["F"] < 0.7 else 0) for r in rows if r["F"] is not None and r["p_suff"] is not None]
    low_cr = [(r["p_suff"], 1 if r["CR"] is not None and r["CR"] < 0.6 else 0) for r in rows if r["CR"] is not None and r["p_suff"] is not None]

    def esc_recall(items: list[tuple[float, int]], tau: float) -> float | None:
        lows = [p for p, y in items if y == 1]
        if not lows:
            return None
        return sum(1 for p in lows if route({"is_sufficient": p, "is_partial_missing_branch": 0, "is_insufficient_hard_case": 0}, tau)[0] == "ESCALATE_TO_HUMAN") / len(lows)

    L += [
        "",
        "## 2. 判别区分度（p_sufficient 越低 = 材料越不足）",
        "",
        "| 目标 | n | Spearman | Pearson | AUROC(-p_sufficient) | τ=0.5 低分拦截召回 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, items, ys in (
        ("F（阶段1）", pairs, fs),
        ("CR（R32）", crpairs, crs),
    ):
        L.append(
            f"| {name} | {len(items)} | {fnum(spearman(ps if name.startswith('F') else psc, ys))} | "
            f"{fnum(pearson(ps if name.startswith('F') else psc, ys))} | "
            f"{fnum(auc([-p for p, _ in (low_f if name.startswith('F') else low_cr)], [y for _, y in (low_f if name.startswith('F') else low_cr)]))} | "
            f"{fnum(esc_recall(low_f if name.startswith('F') else low_cr, 0.5))} |"
        )

    L += [
        "",
        "## 3. 阈值扫描：Coverage × F@Auto（τ=0.5 路由字段见第 1 节）",
        "",
        "| τ | Coverage(放行60题占比) | F@Auto | F@Escalate | 低F(<0.7)拦截召回 | 低CR(<0.6)拦截召回 |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for tau in TAUS:
        auto = [r for r in rows if r["F"] is not None and route({"is_sufficient": r["p_suff"], "is_partial_missing_branch": 0, "is_insufficient_hard_case": 0}, tau)[0] == "AUTO_ANSWER"]
        esc = [r for r in rows if r["F"] is not None and route({"is_sufficient": r["p_suff"], "is_partial_missing_branch": 0, "is_insufficient_hard_case": 0}, tau)[0] != "AUTO_ANSWER"]
        L.append(
            f"| {tau:.1f} | {len(auto)}/{len(rows)} ({len(auto)/len(rows):.1%}) | "
            f"{fnum(sum(r['F'] for r in auto)/len(auto) if auto else None, 4)} | "
            f"{fnum(sum(r['F'] for r in esc)/len(esc) if esc else None, 4)} | "
            f"{fnum(esc_recall(low_f, tau))} | {fnum(esc_recall(low_cr, tau))} |"
        )

    L += [
        "",
        "## 4. 两类转人工原因抽检（τ=0.5）",
        "",
        "说明：抽检以 R32 的 CR 和阶段 1 的 F 作为一致性代理，非人工金标裁定。",
        "PARTIAL_MISSING_BRANCH 预期主流程材料仍在（CR 通常 ≥0.6）；INSUFFICIENT_HARD_CASE 预期 CR 或 F 偏低。",
        "",
    ]
    for reason in ("PARTIAL_MISSING_BRANCH", "INSUFFICIENT_HARD_CASE"):
        grp = [r for r in rows if r["reason"] == reason]
        if not grp:
            L += [f"### {reason}：0 题", ""]
            continue
        if reason == "PARTIAL_MISSING_BRANCH":
            ok = sum(1 for r in grp if r["CR"] is not None and r["CR"] >= 0.6)
            rule = "CR ≥ 0.6"
        else:
            ok = sum(1 for r in grp if r["CR"] is not None and (r["CR"] < 0.6 or (r["F"] is not None and r["F"] < 0.7)))
            rule = "CR < 0.6 或 F < 0.7"
        L += [
            f"### {reason}：{len(grp)} 题；代理一致 {ok}/{len(grp)}（判据 {rule}）",
            "",
            "| qid | p_partial | p_hard | F | G | CR | 阶段1 factuality_reason（截断） | R32 context_recall_reason（截断） |",
            "|---|---:|---:|---:|---:|---:|---|---|",
        ]
        for r in grp[:5]:
            L.append(
                f"| {r['qid']} | {fnum(r['p_partial'])} | {fnum(r['p_hard'])} | {fnum(r['F'])} | "
                f"{fnum(r['G'])} | {fnum(r['CR'])} | {r['f_reason'][:110]} | {r['cr_reason'][:110]} |"
            )
        L.append("")

    L += [
        "## 5. 风险提示",
        "",
        "- 阶段 1 作答与评委同为 gpt-6.1-sol，存在同族自评（self-preference）风险；F 只作内部上限摸底。",
        "- JEV 概率是判别器打分，不是金标；阈值扫描为离线观察，未做异构评委复核。",
        "",
    ]
    REPORT_PATH.write_text("\n".join(L), encoding="utf-8")
    print(f"-> {REPORT_PATH}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    if args.smoke:
        smoke()
    elif args.run:
        run_all()
    elif args.report:
        report()
    else:
        ap.error("需要 --smoke / --run / --report 之一")


if __name__ == "__main__":
    main()
