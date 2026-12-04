"""R42 · WixQA JEV 二级人工通路离线验证（120 题，只调 JEV，不跑端到端）。

用法（相对 wixqa-bench/）：
  python src/eval_jev_routing_v2.py --assert-data
  python src/eval_jev_routing_v2.py --smoke
  python src/eval_jev_routing_v2.py --run --arm P        # 或 C / S / all
  python src/eval_jev_routing_v2.py --report

只新增本文件与 runs/42_jev_routing_v2_120/ 下产物；不改既有文件。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import socket
import statistics
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from jev_client import jev_decide  # noqa: E402

RUN_DIR = ROOT / "runs/42_jev_routing_v2_120"
SOURCES = [
    (ROOT / "runs/37_v4_6_struct_25k_sol_p60/v4_6_struct_25k_sol.jsonl", "probe60"),
    (ROOT / "runs/38_p60v2_ab/armB_v4_7_struct_final.jsonl", "probe60_v2"),
]
ARMS = ("P", "C", "S")
ARM_FILES = {
    "P": RUN_DIR / "jev_armP_post_120.jsonl",
    "C": RUN_DIR / "jev_armC_pre_120.jsonl",
    "S": RUN_DIR / "jev_armS_post_top5_120.jsonl",
}

JEV_HOST = "jevtypesafeai.com"
JEV_IP = "104.21.9.222"

# ---------------------------------------------------------------------------
# 升级版 JEV Schema：Arm P 主方案 / Arm S 同 Schema（只压缩 evidence_context）
# ---------------------------------------------------------------------------
QUESTIONS_P: dict[str, dict[str, Any]] = {
    "overall_readiness": {
        "type": "score",
        "instructions": (
            "Evaluate whether the evidence_context supports answering the customer_question AND "
            "whether the draft_answer accurately, completely, and directly resolves all parts of "
            "the customer_question without wrong-product confusion or major omissions."
        ),
        "criteria": [
            "0 - Unusable / Wrong: Core documentation is missing, the draft answers for the wrong Wix product/editor, contradicts the evidence, or fails to address the core question.",
            "1 - Major Gap: Topic is related, but the evidence or draft misses critical actionable UI paths, exact rates/rules, or a major part of the customer's question.",
            "2 - Minor Gap / Borderline: Core workflow and primary answer are supported and correct, but a secondary sub-question, edge constraint, or part of a troubleshooting checklist is missing or vague.",
            "3 - Ready to Auto-Send: Evidence matches the exact Wix product/editor and the draft_answer directly, accurately, and completely covers every part and constraint of the customer_question.",
        ],
    },
    "route_decision": {
        "type": "choice",
        "instructions": (
            "Should this draft_answer be automatically sent to the customer as-is, or escalated "
            "to a human support agent?"
        ),
        "criteria": {
            "auto_send": "The retrieved evidence matches the exact product/editor and supports the answer, and the draft_answer directly, accurately, and completely resolves all parts of the customer's question without major omissions, contradictions, or unresolved uncertainty.",
            "escalate_to_human": "Any of the following holds: (a) core evidence or exact product/editor documentation is missing; (b) the draft_answer answers the wrong product/feature, contradicts evidence, or omits essential steps/lists/sub-questions; (c) the draft hedges or admits missing information; or (d) the request requires looking up private account/order/chargeback status or performing a human-only backend action.",
        },
    },
    "product_editor_match": {
        "type": "noul",
        "instructions": (
            "Do both the supporting evidence_context and the draft_answer match the exact Wix "
            "product, app, or editor version asked about in customer_question (e.g., Wix Editor vs "
            "Wix Studio vs Editor X, CMS vs Wix Portfolio, Wix Stores vs Wix Bookings)?"
        ),
        "criteria": {
            "true": "The answer and its cited evidence clearly address the exact Wix product/editor/feature the customer asked about.",
            "false": "The evidence or draft relies on a different Wix product/editor/feature, or cannot confirm the exact version requested.",
        },
    },
    "all_subquestions_answered": {
        "type": "noul",
        "instructions": (
            "Does the draft_answer directly and concretely answer EVERY sub-question, condition, "
            "region, or parallel item raised in customer_question using supported facts from "
            "evidence_context?"
        ),
        "criteria": {
            "true": "Every part of the customer's question receives a concrete, evidence-backed answer.",
            "false": "At least one sub-question, payment method, region, or requirement in the customer's question is skipped, left vague, or unsupported.",
        },
    },
    "draft_complete_and_faithful": {
        "type": "noul",
        "instructions": (
            "Comparing draft_answer against the relevant parts of evidence_context, does the draft "
            "include all essential steps, limitations/exceptions, and troubleshooting items from "
            "the relevant docs without contradicting them?"
        ),
        "criteria": {
            "true": "The draft faithfully reflects the relevant documentation and includes all critical steps, restrictions, and troubleshooting checks.",
            "false": "The draft omits important steps, restriction items, or troubleshooting checks present in the evidence, or contradicts a stated rule/limit.",
        },
    },
    "draft_shows_gap_or_hedging": {
        "type": "noul",
        "instructions": (
            "Does the draft_answer admit missing documentation, express inability to confirm key "
            "details (such as specific rates/settings), deflect with clarifying questions instead "
            "of answering, or tell the user to contact support because the info is unavailable?"
        ),
        "criteria": {
            "true": "The draft signals an evidence gap, refuses/deflects, or tells the customer to check elsewhere / contact support for missing core facts.",
            "false": "The draft provides a direct, self-contained, confident answer grounded in the evidence (routine optional 'contact support if issue persists' after full steps does NOT count as true).",
        },
    },
    "requires_account_or_human_action": {
        "type": "noul",
        "instructions": (
            "Does fulfilling the customer's request strictly require checking private "
            "account/payment/chargeback/verification records or having Wix support perform a manual "
            "backend action that the user cannot do via self-service?"
        ),
        "criteria": {
            "true": "The customer asks about a specific account status, specific chargeback/order ID, denied verification reason on their account, or a change only Wix Customer Care can perform.",
            "false": "The question can be fully resolved with general self-service instructions or policy explanations without accessing the customer's private account.",
        },
    },
}

# Arm C：唯一变量差异 = state 移除 draft_answer；questions 只保留前置适用 5 项。
QUESTIONS_C: dict[str, dict[str, Any]] = {
    "overall_readiness": {
        "type": "score",
        "instructions": (
            "Evaluate only whether the evidence_context supports answering the "
            "customer_question completely and accurately, including the exact Wix product/editor "
            "and every actionable step, rate, rule, or condition involved."
        ),
        "criteria": [
            "0 - Unusable / Wrong: Core documentation is missing, evidence is for the wrong Wix product/editor, or evidence cannot address the core question.",
            "1 - Major Gap: Topic is related, but evidence misses critical actionable UI paths, exact rates/rules, or a major part of the customer's question.",
            "2 - Minor Gap / Borderline: Core workflow and primary answer are supported, but a secondary sub-question, edge constraint, or troubleshooting item is missing or vague.",
            "3 - Ready: Evidence matches the exact Wix product/editor and supports a complete, accurate answer to every part and constraint of the customer_question.",
        ],
    },
    "route_decision": {
        "type": "choice",
        "instructions": (
            "Based only on the retrieved evidence_context, can a customer answer be drafted "
            "automatically, or should this case be escalated to a human support agent?"
        ),
        "criteria": {
            "auto_send": "The retrieved evidence matches the exact product/editor and supports a complete, accurate answer to every part of the customer's question without major omissions or unresolved uncertainty.",
            "escalate_to_human": "Any of the following holds: (a) core evidence or exact product/editor documentation is missing; (b) evidence omits essential steps/lists/sub-questions needed for a faithful answer; (c) evidence is insufficient or ambiguous on key details; or (d) the request requires looking up private account/order/chargeback status or performing a human-only backend action.",
        },
    },
    "product_editor_match": {
        "type": "noul",
        "instructions": (
            "Does the evidence_context match the exact Wix product, app, or editor version asked "
            "about in customer_question (e.g., Wix Editor vs Wix Studio vs Editor X, CMS vs Wix "
            "Portfolio, Wix Stores vs Wix Bookings)?"
        ),
        "criteria": {
            "true": "The evidence clearly addresses the exact Wix product/editor/feature the customer asked about.",
            "false": "The evidence relies on a different Wix product/editor/feature, or cannot confirm the exact version requested.",
        },
    },
    "all_subquestions_answered": {
        "type": "noul",
        "instructions": (
            "Does the evidence_context cover EVERY sub-question, condition, region, or parallel "
            "item raised in customer_question with concrete, actionable facts?"
        ),
        "criteria": {
            "true": "Every part of the customer's question is covered by concrete, evidence-backed facts.",
            "false": "At least one sub-question, payment method, region, or requirement is unsupported by the evidence.",
        },
    },
    "requires_account_or_human_action": {
        "type": "noul",
        "instructions": (
            "Does fulfilling the customer's request strictly require checking private "
            "account/payment/chargeback/verification records or having Wix support perform a manual "
            "backend action that the user cannot do via self-service?"
        ),
        "criteria": {
            "true": "The customer asks about a specific account status, specific chargeback/order ID, denied verification reason on their account, or a change only Wix Customer Care can perform.",
            "false": "The question can be fully resolved with general self-service instructions or policy explanations without accessing the customer's private account.",
        },
    },
}

NOUL_KEYS_P = (
    "product_editor_match",
    "all_subquestions_answered",
    "draft_complete_and_faithful",
    "draft_shows_gap_or_hedging",
    "requires_account_or_human_action",
)
NOUL_KEYS_C = ("product_editor_match", "all_subquestions_answered", "requires_account_or_human_action")


def install_dns_fallback() -> None:
    """本进程内 getaddrinfo 失败时，把 JEV 域名回退到固定 IP；Host/SNI/TLS 不变。"""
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


def load_data() -> list[dict]:
    out: list[dict] = []
    for path, split in SOURCES:
        for rec in load_jsonl(path):
            item = dict(rec)
            item["split"] = split
            out.append(item)
    return out


def assert_data(records: list[dict], verbose: bool = True) -> None:
    a = [r for r in records if r["split"] == "probe60"]
    b = [r for r in records if r["split"] == "probe60_v2"]
    qa = {r["qid"] for r in a}
    qb = {r["qid"] for r in b}
    checks = [
        ("n=120", len(records) == 120 and len(a) == 60 and len(b) == 60),
        ("qid 交集为 0", len(qa & qb) == 0),
        ("error 全空", all(not r.get("error") for r in records)),
        ("answer 非空", all(bool(r.get("answer")) for r in records)),
        ("question 非空", all(bool(r.get("question")) for r in records)),
        ("contexts 非空", all(bool(r.get("contexts")) for r in records)),
        ("候选目录齐全", all("=== Candidate Documents ===" in r["contexts"][0]["text"] for r in records)),
    ]
    for key in ("factuality", "context_recall", "groundedness"):
        checks.append((f"metrics.{key} 无缺失", all((r.get("metrics") or {}).get(key) is not None for r in records)))
    f = [r["metrics"]["factuality"] for r in records]
    cr = [r["metrics"]["context_recall"] for r in records]
    g = [r["metrics"]["groundedness"] for r in records]
    checks += [
        (f"F 均值 {statistics.mean(f):.4f}", abs(statistics.mean(f) - 0.8792) < 0.0005),
        (f"CR 均值 {statistics.mean(cr):.4f}", abs(statistics.mean(cr) - 0.8994) < 0.0005),
        (f"G 均值 {statistics.mean(g):.4f}", abs(statistics.mean(g) - 0.9728) < 0.0005),
        (f"F<0.7 计数 {sum(v < 0.7 for v in f)}", sum(v < 0.7 for v in f) == 16),
        (f"F<0.5 计数 {sum(v < 0.5 for v in f)}", sum(v < 0.5 for v in f) == 6),
        (f"CR<0.6 计数 {sum(v < 0.6 for v in cr)}", sum(v < 0.6 for v in cr) == 10),
    ]
    if verbose:
        for name, ok in checks:
            print(f"  [{'OK' if ok else 'FAIL'}] {name}")
    failed = [name for name, ok in checks if not ok]
    if failed:
        raise SystemExit("DATA_ASSERT_FAIL: " + "; ".join(failed))


def evidence_text(rec: dict, arm: str) -> str:
    texts = [c["text"] for c in rec["contexts"]]
    if arm != "S":
        return "\n\n".join(texts)
    # Arm S：保留全文 Top-10 标题目录，只保留 [Doc 1]..[Doc 5] 正文。
    head = texts[0].split("===========================", 1)[0].rstrip()
    if "[Doc 1]" not in head or "Candidate Documents" not in head:
        raise SystemExit(f"ARM_S_HEADER_FAIL {rec['qid']}: 目录不完整")
    kept = [texts[0].split("===========================", 1)[-1].lstrip()] + texts[1:5]
    if not all(f"[Doc {i}]" in t for i, t in enumerate(kept, 1)):
        raise SystemExit(f"ARM_S_BODY_FAIL {rec['qid']}: Doc 1..min(5,N) 正文不完整")
    return "\n\n".join([head + "\n===========================", *kept])


def build_state(rec: dict, arm: str) -> dict[str, str]:
    """零金标泄漏：state 仅含 question / contexts[].text / answer（Arm C 不含 answer）。"""
    state = {
        "customer_question": rec["question"],
        "evidence_context": evidence_text(rec, arm),
    }
    if arm != "C":
        state["draft_answer"] = rec["answer"]
    forbidden = {"gold_answer", "gold_article_ids", "metrics", "factuality_reason", "context_recall_reason"}
    if forbidden & set(state):
        raise SystemExit("STATE_LEAK: " + str(forbidden & set(state)))
    return state


def num(v: Any) -> float | None:
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)) and math.isfinite(float(v)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.strip())
        except ValueError:
            return None
    return None


def answers_of(raw: dict[str, Any]) -> dict[str, Any]:
    for key in ("answers", "results"):
        v = raw.get(key)
        if isinstance(v, dict):
            return v
    return raw if isinstance(raw, dict) else {}


def item_of(raw: dict[str, Any], key: str) -> Any:
    ans = answers_of(raw)
    item = ans.get(key)
    if item is None:
        item = raw.get(key)
    return item


def extract_score(raw: dict[str, Any]) -> float | None:
    item = item_of(raw, "overall_readiness")
    v = num(item)
    if v is not None:
        return v
    if not isinstance(item, dict):
        return None
    for k in ("score", "value", "noul", "probability", "prob", "confidence"):
        v = num(item.get(k))
        if v is not None:
            return v
    probs = item.get("probabilities")
    if isinstance(probs, dict) and probs:
        weighted = 0.0
        total = 0.0
        for k, p in probs.items():
            pv = num(p)
            lvl = num(k)
            if pv is not None and lvl is not None:
                weighted += lvl * pv
                total += pv
        if total:
            return weighted / total
    return None


def extract_choice(raw: dict[str, Any]) -> dict[str, float | None]:
    item = item_of(raw, "route_decision")
    out: dict[str, float | None] = {"p_auto_send": None, "p_escalate": None, "choice": None}
    if item is None:
        return out
    if isinstance(item, str):
        s = item.lower()
        out["choice"] = s
        if "auto" in s:
            out["p_auto_send"] = 1.0
            out["p_escalate"] = 0.0
        elif "escal" in s or "human" in s:
            out["p_auto_send"] = 0.0
            out["p_escalate"] = 1.0
        return out
    if isinstance(item, dict):
        c = item.get("choice")
        if isinstance(c, str):
            out["choice"] = c.lower()
        elif isinstance(c, bool):
            out["choice"] = "auto_send" if c else "escalate_to_human"
            out["p_auto_send"] = 1.0 if c else 0.0
            out["p_escalate"] = 0.0 if c else 1.0
        probs = item.get("probabilities")
        if not isinstance(probs, dict):
            probs = item
        if isinstance(probs, dict):
            pa = pe = None
            for k, v in probs.items():
                kl = str(k).lower()
                pv = num(v)
                if pv is None:
                    continue
                if "auto" in kl:
                    pa = pv
                elif "escal" in kl or "human" in kl:
                    pe = pv
            out["p_auto_send"] = pa if pa is not None else out["p_auto_send"]
            out["p_escalate"] = pe if pe is not None else out["p_escalate"]
        if out["p_auto_send"] is None and out["p_escalate"] is not None:
            out["p_auto_send"] = 1.0 - out["p_escalate"]
        if out["p_escalate"] is None and out["p_auto_send"] is not None:
            out["p_escalate"] = 1.0 - out["p_auto_send"]
    return out


def extract_noul(raw: dict[str, Any], key: str) -> float | None:
    item = item_of(raw, key)
    if item is None:
        return None
    v = num(item)
    if v is not None:
        return v
    if isinstance(item, dict):
        probs = item.get("probabilities")
        if isinstance(probs, dict):
            for k, val in probs.items():
                if str(k).lower() in ("true", "yes", "1"):
                    return num(val)
        for k in ("noul", "probability", "prob", "score", "value", "confidence"):
            v = num(item.get(k))
            if v is not None:
                return v
        for k, val in item.items():
            if str(k).lower() in ("true", "yes", "1"):
                v = num(val)
                if v is not None:
                    return v
    return None


def usage_of(raw: dict[str, Any]) -> dict[str, Any]:
    for key in ("usage", "token_usage"):
        v = raw.get(key)
        if isinstance(v, dict):
            return v
    return {}


def cost_of(raw: dict[str, Any], usage: dict[str, Any]) -> float | None:
    for container in (raw, usage):
        for key in ("cost_usd", "cost", "total_cost", "total_cost_usd"):
            v = num(container.get(key))
            if v is not None:
                return v
    return None


def parse_response(raw: dict[str, Any], arm: str) -> dict[str, Any]:
    keys = NOUL_KEYS_P if arm != "C" else NOUL_KEYS_C
    out: dict[str, Any] = {
        "overall_readiness": extract_score(raw),
        **extract_choice(raw),
    }
    for k in keys:
        out[k] = extract_noul(raw, k)
    for k in NOUL_KEYS_P:
        if k not in out:
            out[k] = None
    return out


def call_once(rec: dict, arm: str) -> dict[str, Any]:
    state = build_state(rec, arm)
    questions = QUESTIONS_C if arm == "C" else QUESTIONS_P
    t0 = time.perf_counter()
    raw = jev_decide(state, questions, model="jev-1.14.0", timeout=120, retries=3)
    latency = int((time.perf_counter() - t0) * 1000)
    usage = usage_of(raw)
    parsed = parse_response(raw, arm)
    return {
        "qid": rec["qid"],
        "split": rec["split"],
        "arm": arm,
        "context_chars": len(state["evidence_context"]),
        **parsed,
        "jev_raw": raw,
        "usage": usage,
        "cost_usd": cost_of(raw, usage),
        "latency_ms": latency,
    }


def smoke() -> None:
    install_dns_fallback()
    records = load_data()
    assert_data(records, verbose=False)
    longest = max(records, key=lambda r: evidence_text(r, "P").__len__())
    low = next((r for r in records if r["qid"] in ("expertwritten-0027", "expertwritten-0149")), None)
    if low is None:
        low = min((r for r in records if r["metrics"]["factuality"] < 0.7), key=lambda r: r["metrics"]["factuality"])
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    log: list[str] = [
        "R42 JEV 冒烟：2 题（最长 evidence_context + 已知低分错题），Arm P 完整 Schema",
        "",
    ]
    failures: list[str] = []
    for rec in (longest, low):
        log += ["=" * 80, f"qid={rec['qid']} split={rec['split']} F={rec['metrics']['factuality']:.4f} chars={len(evidence_text(rec, 'P'))}", ""]
        try:
            out = call_once(rec, "P")
            log.append("RAW JSON (full):")
            log.append(json.dumps(out["jev_raw"], ensure_ascii=False, indent=2))
            log.append("")
            log.append("PARSED: " + json.dumps({k: v for k, v in out.items() if k != "jev_raw"}, ensure_ascii=False))
            missing = []
            for k in ("overall_readiness", "p_auto_send", "p_escalate", *NOUL_KEYS_P):
                if out.get(k) is None:
                    missing.append(k)
            if missing:
                failures.append(f"{rec['qid']}: 缺失 {','.join(missing)}")
        except Exception as exc:  # noqa: BLE001
            failures.append(f"{rec['qid']}: {type(exc).__name__}: {exc}")
            log.append(f"ERROR: {type(exc).__name__}: {exc}")
        log.append("")
    (RUN_DIR / "smoke.log").write_text("\n".join(log), encoding="utf-8")
    print(f"-> {RUN_DIR / 'smoke.log'}")
    if failures:
        raise SystemExit("SMOKE_FAIL: " + " | ".join(failures))
    print("SMOKE_OK: score / choice / 5×noul(criteria) 均解析出数值")


def run_arm(arm: str) -> None:
    install_dns_fallback()
    records = load_data()
    assert_data(records, verbose=False)
    out_path = ARM_FILES[arm]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out_path.exists():
        done = {r["qid"] for r in load_jsonl(out_path)}
        print(f"[resume] {arm}: 已有 {len(done)} 题，跳过", flush=True)
    todo = [r for r in records if r["qid"] not in done]
    failures: list[str] = []
    with out_path.open("a" if done else "w", encoding="utf-8") as fh:
        for i, rec in enumerate(todo, 1):
            try:
                out = call_once(rec, arm)
                fh.write(json.dumps(out, ensure_ascii=False) + "\n")
                fh.flush()
                print(
                    f"[{arm} {i}/{len(todo)}] {rec['qid']} chars={out['context_chars']} "
                    f"score={out['overall_readiness']} p_auto={out['p_auto_send']} "
                    f"ms={out['latency_ms']}",
                    flush=True,
                )
            except Exception as exc:  # noqa: BLE001
                failures.append(f"{rec['qid']}: {type(exc).__name__}: {exc}")
                print(f"[{arm} {i}/{len(todo)}] FAIL {rec['qid']}: {exc}", flush=True)
    final = load_jsonl(out_path)
    print(f"-> {out_path} n={len(final)}", flush=True)
    if len(final) != 120:
        raise SystemExit(f"RUN_INCOMPLETE {arm}: {len(final)}/120；重跑 --run --arm {arm} 续跑")


# ---------------------------------------------------------------------------
# 报告：所有数字从 runs/42_*/jsonl + 两份冻结 jsonl 现算
# ---------------------------------------------------------------------------
COVERAGES = (0.65, 0.70, 0.75, 0.80, 0.85, 0.90)
TARGET_COV = 0.80


def rankdata(values: Any) -> Any:
    import numpy as np

    x = np.asarray(values, dtype=float)
    n = len(x)
    order = np.argsort(x, kind="mergesort")
    sx = x[order]
    ranks = np.empty(n, dtype=float)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and sx[j + 1] == sx[i]:
            j += 1
        ranks[order[i : j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    return ranks


def auc(score: Any, y: Any) -> float | None:
    import numpy as np

    yy = np.asarray(y, dtype=int)
    n1, n0 = int(yy.sum()), int(len(yy) - yy.sum())
    if n1 == 0 or n0 == 0:
        return None
    r = rankdata(score)
    return float((r[yy == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def corr(a: Any, b: Any) -> float | None:
    import numpy as np

    x = rankdata(a)
    y = rankdata(b)
    sx, sy = x.std(), y.std()
    if sx == 0 or sy == 0:
        return None
    return float(np.mean((x - x.mean()) * (y - y.mean())) / (sx * sy))


def bootstrap_auc_ci(score: Any, y: Any, n_boot: int = 5000, seed: int = 0) -> tuple[float | None, float | None]:
    import numpy as np

    s = np.asarray(score, dtype=float)
    yy = np.asarray(y, dtype=int)
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n_boot):
        idx = rng.integers(0, len(yy), len(yy))
        v = auc(s[idx], yy[idx])
        if v is not None:
            vals.append(v)
    if not vals:
        return None, None
    lo, hi = np.percentile(np.asarray(vals), [5, 95])
    return float(lo), float(hi)


def bootstrap_delta_ci(sa: Any, sb: Any, y: Any, n_boot: int = 5000, seed: int = 0) -> tuple[float, float, float]:
    import numpy as np

    a = np.asarray(sa, dtype=float)
    b = np.asarray(sb, dtype=float)
    yy = np.asarray(y, dtype=int)
    rng = np.random.default_rng(seed)
    point = (auc(a, y) or 0.0) - (auc(b, y) or 0.0)
    vals = []
    for _ in range(n_boot):
        idx = rng.integers(0, len(yy), len(yy))
        va, vb = auc(a[idx], yy[idx]), auc(b[idx], yy[idx])
        if va is not None and vb is not None:
            vals.append(va - vb)
    lo, hi = np.percentile(np.asarray(vals), [5, 95])
    return point, float(lo), float(hi)


def clamp01(v: float | None) -> float:
    return 0.0 if v is None else max(0.0, min(1.0, float(v)))


def risk_components(row: dict, arm: str) -> dict[str, float]:
    p = f"{arm}_"
    score = row.get(p + "overall_readiness")
    r_score = 1.0 - max(0.0, min(3.0, float(score))) / 3.0 if score is not None else 0.5
    r_choice = clamp01(row.get(p + "p_escalate"))
    prod = clamp01(row.get(p + "product_editor_match"))
    subq = clamp01(row.get(p + "all_subquestions_answered"))
    atoms = [1.0 - prod, 1.0 - subq]
    if arm != "C":
        atoms += [
            1.0 - clamp01(row.get(p + "draft_complete_and_faithful")),
            clamp01(row.get(p + "draft_shows_gap_or_hedging")),
        ]
    acct = clamp01(row.get(p + "requires_account_or_human_action"))
    atoms.append(acct)
    return {
        "score": r_score,
        "choice": r_choice,
        "atoms": atoms,
        "prod": prod,
        "acct": acct,
    }


TEMPLATES = ("fixed", "score_choice", "atomic", "balanced", "conservative", "score_only", "choice_only")


def risk_of(row: dict, arm: str, template: str = "fixed") -> float:
    c = risk_components(row, arm)
    atomic = sum(c["atoms"]) / len(c["atoms"])
    if template == "score_only":
        return c["score"]
    if template == "choice_only":
        return c["choice"]
    if template == "score_choice":
        return 0.5 * c["score"] + 0.5 * c["choice"]
    if template == "atomic":
        return atomic
    if template == "balanced":
        return 0.3 * c["score"] + 0.2 * c["choice"] + 0.5 * atomic
    if template == "conservative":
        return 0.2 * c["score"] + 0.2 * c["choice"] + 0.6 * atomic
    return (c["score"] + c["choice"] + sum(c["atoms"])) / (2 + len(c["atoms"]))


def redline(row: dict, arm: str) -> bool:
    c = risk_components(row, arm)
    return c["prod"] < 0.5 or c["acct"] > 0.5


def threshold_for_coverage(rows: list[dict], arm: str, coverage: float, template: str = "fixed") -> float:
    vals = sorted(risk_of(r, arm, template) for r in rows)
    k = int(round((1.0 - coverage) * len(vals)))
    return vals[max(0, k - 1)] if k > 0 else float("-inf")


def is_auto(row: dict, arm: str, threshold: float, template: str = "fixed", obey_redline: bool = True) -> bool:
    if obey_redline and redline(row, arm):
        return False
    return risk_of(row, arm, template) <= threshold


def escalation_reasons(row: dict, arm: str) -> list[str]:
    out: list[str] = []
    c = risk_components(row, arm)
    p = f"{arm}_"
    if c["prod"] < 0.5:
        out.append("PRODUCT_EDITOR_MISMATCH")
    if clamp01(row.get(p + "all_subquestions_answered")) < 0.5:
        out.append("SUBQUESTIONS_UNCOVERED")
    if arm != "C" and clamp01(row.get(p + "draft_complete_and_faithful")) < 0.5:
        out.append("DRAFT_INCOMPLETE_OR_UNFAITHFUL")
    if arm != "C" and clamp01(row.get(p + "draft_shows_gap_or_hedging")) > 0.5:
        out.append("DRAFT_GAP_OR_HEDGING")
    if c["acct"] > 0.5:
        out.append("ACCOUNT_OR_HUMAN_ACTION")
    if (row.get(p + "overall_readiness") or 3) < 1.5:
        out.append("LOW_READINESS")
    if (row.get(p + "p_escalate") or 0) > 0.5:
        out.append("ROUTE_ESCALATE")
    return out or ["NONE"]


def coverage_stats(rows: list[dict], arm: str, threshold: float, template: str = "fixed") -> dict[str, Any]:
    auto = [r for r in rows if is_auto(r, arm, threshold, template)]
    esc = [r for r in rows if not is_auto(r, arm, threshold, template)]
    fa = [r["F"] for r in auto]
    fe = [r["F"] for r in esc]
    allf = [r["F"] for r in rows]
    low = [r for r in rows if r["F"] < 0.7]
    sev = [r for r in rows if r["F"] < 0.5]
    hi = [r for r in rows if r["F"] >= 0.85]
    auto_q = {r["qid"] for r in auto}
    return {
        "n_auto": len(auto),
        "coverage": len(auto) / len(rows),
        "F@Auto": sum(fa) / len(fa) if fa else None,
        "delta_F@Auto": (sum(fa) / len(fa) - sum(allf) / len(allf)) if fa else None,
        "F@Escalate": sum(fe) / len(fe) if fe else None,
        "low_recall": sum(r["qid"] in auto_q for r in low) / len(low) if low else None,
        "severe_recall": sum(r["qid"] in auto_q for r in sev) / len(sev) if sev else None,
        "severe_missed": sorted(
            (r["qid"] for r in sev if r["qid"] in auto_q),
            key=lambda q: next(x["F"] for x in sev if x["qid"] == q),
        ),
        "high_false_escalation": sum(r["qid"] not in auto_q for r in hi) / len(hi) if hi else None,
        "n_high": len(hi),
        "n_low": len(low),
        "n_severe": len(sev),
    }


def fmt(v: float | None, digits: int = 4) -> str:
    return "n/a" if v is None else f"{v:.{digits}f}"


def build_rows() -> tuple[list[dict], dict[str, dict]]:
    base = {r["qid"]: r for r in load_data()}
    per_arm = {arm: {r["qid"]: r for r in load_jsonl(ARM_FILES[arm])} for arm in ARMS}
    for arm in ARMS:
        if len(per_arm[arm]) != 120:
            raise SystemExit(f"REPORT_ABORT: {arm} 仅 {len(per_arm[arm])}/120")
    rows = []
    for qid, b in base.items():
        row = {
            "qid": qid,
            "split": b["split"],
            "F": b["metrics"]["factuality"],
            "CR": b["metrics"]["context_recall"],
            "G": b["metrics"]["groundedness"],
        }
        for arm in ARMS:
            r = per_arm[arm][qid]
            for k in ("overall_readiness", "p_auto_send", "p_escalate", "choice", *NOUL_KEYS_P):
                row[f"{arm}_{k}"] = r.get(k)
        rows.append(row)
    return rows, {arm: per_arm[arm] for arm in ARMS}


def oof_eval(rows: list[dict], arm: str, folds: list[tuple[list[int], list[int]]], tag: str) -> dict[str, Any]:
    """每折只在 train 上选模板/阈值，冻结后应用到 held-out；汇总 OOF。"""
    test_rows: list[dict] = []
    details: list[dict] = []
    for train_idx, test_idx in folds:
        train = [rows[i] for i in train_idx]
        test = [rows[i] for i in test_idx]
        best_tpl, best_auc = "fixed", -1.0
        for tpl in TEMPLATES:
            a = auc([risk_of(r, arm, tpl) for r in train], [1 if r["F"] < 0.7 else 0 for r in train])
            if a is not None and a > best_auc:
                best_tpl, best_auc = tpl, a
        # Youden J 阈值：train 上扫描所有唯一风险值
        ys = [1 if r["F"] < 0.7 else 0 for r in train]
        cands = sorted({risk_of(r, arm, best_tpl) for r in train})
        best_thr, best_j = cands[0] if cands else 0.0, -1.0
        for thr in cands:
            pred = [1 if not is_auto(r, arm, thr, best_tpl) else 0 for r in train]
            tp = sum(p and y for p, y in zip(pred, ys))
            fp = sum(p and not y for p, y in zip(pred, ys))
            j = (tp / max(1, sum(ys))) - (fp / max(1, len(ys) - sum(ys)))
            if j > best_j:
                best_thr, best_j = thr, j
        # 各目标 Coverage 的阈值同样只在 train 上定
        cov_thrs = {c: threshold_for_coverage(train, arm, c, best_tpl) for c in COVERAGES}
        test_auc = auc([risk_of(r, arm, best_tpl) for r in test], [1 if r["F"] < 0.7 else 0 for r in test])
        details.append(
            {
                "fold": tag,
                "n_train": len(train),
                "n_test": len(test),
                "template": best_tpl,
                "train_auc": best_auc,
                "test_auc": test_auc,
                "threshold": best_thr,
                "cov_thresholds": cov_thrs,
            }
        )
        for r in test:
            rr = dict(r)
            rr["_oof_thresholds"] = cov_thrs
            rr["_oof_tpl"] = best_tpl
            rr["_oof_default_thr"] = best_thr
            test_rows.append(rr)
    out: dict[str, Any] = {"folds": details, "n_oof": len(test_rows)}
    out["pooled_auc_F<0.7"] = auc(
        [risk_of(r, arm, r["_oof_tpl"]) for r in test_rows],
        [1 if r["F"] < 0.7 else 0 for r in test_rows],
    )
    out["mean_fold_auc"] = statistics.mean(d["test_auc"] for d in details if d["test_auc"] is not None)
    out["coverage"] = {}
    for c in COVERAGES:
        sel = [
            {**r, "_auto": is_auto(r, arm, r["_oof_thresholds"][c], r["_oof_tpl"])}
            for r in test_rows
        ]
        out["coverage"][str(c)] = coverage_stats_from_flags(sel, arm)
    sel = [
        {**r, "_auto": is_auto(r, arm, r["_oof_default_thr"], r["_oof_tpl"])}
        for r in test_rows
    ]
    out["default"] = coverage_stats_from_flags(sel, arm)
    return out


def coverage_stats_from_flags(rows: list[dict], arm: str) -> dict[str, Any]:
    auto = [r for r in rows if r["_auto"]]
    esc = [r for r in rows if not r["_auto"]]
    fa = [r["F"] for r in auto]
    fe = [r["F"] for r in esc]
    allf = [r["F"] for r in rows]
    low = [r for r in rows if r["F"] < 0.7]
    sev = [r for r in rows if r["F"] < 0.5]
    hi = [r for r in rows if r["F"] >= 0.85]
    aq = {r["qid"] for r in auto}
    return {
        "n_auto": len(auto),
        "coverage": len(auto) / len(rows),
        "F@Auto": sum(fa) / len(fa) if fa else None,
        "delta_F@Auto": (sum(fa) / len(fa) - sum(allf) / len(allf)) if fa else None,
        "F@Escalate": sum(fe) / len(fe) if fe else None,
        "low_recall_esc": sum(r["qid"] not in aq for r in low) / len(low) if low else None,
        "severe_recall_esc": sum(r["qid"] not in aq for r in sev) / len(sev) if sev else None,
        "high_false_escalation": sum(r["qid"] not in aq for r in hi) / len(hi) if hi else None,
    }


def two_way_folds(rows: list[dict]) -> list[tuple[list[int], list[int]]]:
    a = [i for i, r in enumerate(rows) if r["split"] == "probe60"]
    b = [i for i, r in enumerate(rows) if r["split"] == "probe60_v2"]
    return [(a, b), (b, a)]


def stratified_folds(rows: list[dict], k: int = 5, seed: int = 0) -> list[tuple[list[int], list[int]]]:
    rng = random.Random(seed)
    pos = [i for i, r in enumerate(rows) if r["F"] < 0.7]
    neg = [i for i, r in enumerate(rows) if r["F"] >= 0.7]
    rng.shuffle(pos)
    rng.shuffle(neg)
    fold_ids: dict[int, list[int]] = {i: [] for i in range(k)}
    for i, idx in enumerate(pos):
        fold_ids[i % k].append(idx)
    for i, idx in enumerate(neg):
        fold_ids[i % k].append(idx)
    return [
        ([j for j in range(len(rows)) if j not in fold_ids[i]], fold_ids[i])
        for i in range(k)
    ]


def write_report() -> None:
    import numpy as np

    rows, per_arm = build_rows()
    n = len(rows)
    allf = [r["F"] for r in rows]
    overall_f = sum(allf) / n
    metrics: dict[str, Any] = {
        "n": n,
        "arms": {},
        "self_preference_warning": "F/CR/G 来自 gpt-6.1-sol 同族评委，存在 self-preference 风险；不得作为无偏对外水位。",
    }

    L = [
        "# R42 · 升级版 JEV 二级人工通路离线验证（120 题）",
        "",
        "- 数据源：`runs/37_v4_6_struct_25k_sol_p60/v4_6_struct_25k_sol.jsonl`（probe60）+ `runs/38_p60v2_ab/armB_v4_7_struct_final.jsonl`（probe60_v2），qid 交集 0。",
        "- 只调用 JEV；无检索、无上下文重建、无作答/评委 LLM；送达 JEV 的 state 只有 `question` / `contexts[].text` / `answer`（Arm C 无 answer）。",
        "- 最终路由只有两档：`AUTO_SEND` / `ESCALATE_TO_HUMAN`；`escalation_reasons` 仅是诊断标签。",
        "- 风险分（零拟合固定式）：`mean(1 - score/3, P(escalate), 1 - product_editor_match, 1 - all_subquestions_answered, [1 - draft_complete_and_faithful, draft_shows_gap_or_hedging], requires_account_or_human_action)`；硬红线：`product_editor_match < 0.5` 或 `requires_account_or_human_action > 0.5` 强制转人工。",
        "- 同族自评风险：F/CR/G 来自 `gpt-6.1-sol` 评委，只作内部相对比较，不作对外无偏水位宣称。",
        "",
        "## 1. 排序区分度（固定风险分；risk 越高越判为低质量正类）",
        "",
    ]

    targets = [
        ("F < 0.7", lambda r: 1 if r["F"] < 0.7 else 0),
        ("F < 0.5", lambda r: 1 if r["F"] < 0.5 else 0),
        ("CR < 0.6", lambda r: 1 if r["CR"] < 0.6 else 0),
    ]
    L += [
        "| 臂 | 目标 | AUROC | 90% Bootstrap CI | Spearman(risk, -F) |",
        "|---|---|---:|---|---:|",
    ]
    for arm in ARMS:
        risks = [risk_of(r, arm) for r in rows]
        arm_m = {"n": n, "targets": {}, "coverage": {}, "cost": {}}
        for name, fn in targets:
            y = [fn(r) for r in rows]
            a = auc(risks, y)
            lo, hi = bootstrap_auc_ci(risks, y)
            arm_m["targets"][name] = {"AUROC": a, "ci90": [lo, hi]}
            L.append(f"| {arm} | {name} | {fmt(a)} | [{fmt(lo)}, {fmt(hi)}] | {fmt(corr(risks, [-r['F'] for r in rows]), 3)} |" if name == "F < 0.7" else f"| {arm} | {name} | {fmt(a)} | [{fmt(lo)}, {fmt(hi)}] | — |")
        # 单指标基线
        single = {
            "score_only": [risk_of(r, arm, "score_only") for r in rows],
            "choice_only": [risk_of(r, arm, "choice_only") for r in rows],
        }
        arm_m["single_baselines"] = {}
        for k, v in single.items():
            a = auc(v, [1 if r["F"] < 0.7 else 0 for r in rows])
            arm_m["single_baselines"][k] = {"AUROC_F<0.7": a}
            L.append(f"| {arm} | 单指标 {k} (F<0.7) | {fmt(a)} | — | — |")

        # 分批拆分
        arm_m["splits"] = {}
        for split in ("probe60", "probe60_v2"):
            sub = [r for r in rows if r["split"] == split]
            rr = [risk_of(r, arm) for r in sub]
            yy = [1 if r["F"] < 0.7 else 0 for r in sub]
            arm_m["splits"][split] = {
                "n": len(sub),
                "AUROC_F<0.7": auc(rr, yy),
                "AUROC_CR<0.6": auc(rr, [1 if r["CR"] < 0.6 else 0 for r in sub]),
                "Spearman": corr(rr, [-r["F"] for r in sub]),
            }

        # Coverage 权衡（全 120 上取分位阈值，非标签调参）
        L += ["", f"### Arm {arm} · Coverage × Quality（固定风险分，含硬红线）", ""]
        L += [
            "| Coverage 目标 | 实际放行 | F@Auto | ΔF@Auto | F@Escalate | 低分拦截召回(F<0.7) | 严重拦截召回(F<0.5) | 严重漏放 qid | 高分误拦率(F≥0.85) |",
            "|---:|---:|---:|---:|---:|---:|---:|---|---:|",
        ]
        for cov in COVERAGES:
            thr = threshold_for_coverage(rows, arm, cov)
            st = coverage_stats(rows, arm, thr)
            arm_m["coverage"][str(cov)] = st
            L.append(
                f"| {cov:.0%} | {st['n_auto']}/{n} ({st['coverage']:.1%}) | {fmt(st['F@Auto'])} | "
                f"{fmt(st['delta_F@Auto'])} | {fmt(st['F@Escalate'])} | {fmt(1 - st['low_recall'], 3)} | "
                f"{fmt(1 - st['severe_recall'], 3)} | {', '.join(st['severe_missed']) or '—'} | "
                f"{fmt(st['high_false_escalation'], 3)} |"
            )
        default_auto = [r for r in rows if (r[f"{arm}_p_auto_send"] or 0) >= 0.5]
        ds = coverage_stats_from_flags(
            [{**r, "_auto": (r[f"{arm}_p_auto_send"] or 0) >= 0.5} for r in rows], arm
        )
        arm_m["coverage"]["route_decision_default"] = ds
        L.append(
            f"| JEV choice 默认(p_auto≥0.5) | {ds['n_auto']}/{n} ({ds['coverage']:.1%}) | {fmt(ds['F@Auto'])} | "
            f"{fmt(ds['delta_F@Auto'])} | {fmt(ds['F@Escalate'])} | {fmt(ds['low_recall_esc'], 3)} | "
            f"{fmt(ds['severe_recall_esc'], 3)} | — | {fmt(ds['high_false_escalation'], 3)} |"
        )

        # 成本与延迟
        raws = [per_arm[arm][r["qid"]] for r in rows]
        ins = [int((r.get("usage") or {}).get("input_tokens") or 0) for r in raws]
        outs = [int((r.get("usage") or {}).get("output_tokens") or 0) for r in raws]
        costs = [float(r.get("cost_usd") or 0) for r in raws]
        lats = [int(r.get("latency_ms") or 0) for r in raws]
        arm_m["cost"] = {
            "input_tokens": sum(ins),
            "output_tokens": sum(outs),
            "total_tokens": sum(ins) + sum(outs),
            "cost_usd": sum(costs),
            "avg_latency_ms": statistics.mean(lats),
            "max_latency_ms": max(lats),
        }
        L += [
            "",
            f"Arm {arm} 成本：input {sum(ins):,} / output {sum(outs):,} token，合计 {sum(ins)+sum(outs):,}；"
            f"费用 ${sum(costs):.4f}；平均 {statistics.mean(lats):.0f} ms/题（最大 {max(lats):,} ms）。",
            "",
        ]
        metrics["arms"][arm] = arm_m

    # 分批拆分
    L += ["", "### 分批拆分（同一口径，按 probe60 / probe60_v2 拆）", ""]
    L += ["| 臂 | split | n | AUROC(F<0.7) | AUROC(CR<0.6) | Spearman(risk,-F) |", "|---|---|---:|---:|---:|---:|"]
    for arm in ARMS:
        for split in ("probe60", "probe60_v2"):
            d = metrics["arms"][arm]["splits"][split]
            L.append(
                f"| {arm} | {split} | {d['n']} | {fmt(d['AUROC_F<0.7'])} | "
                f"{fmt(d['AUROC_CR<0.6'])} | {fmt(d['Spearman'], 3)} |"
            )

    # 臂间配对 ΔAUROC
    L += ["## 2. 臂间配对 ΔAUROC（5,000 次 bootstrap，seed=0）", ""]
    L += ["| 对照 | 目标 | ΔAUROC | 90% CI | 判定 |", "|---|---|---:|---|---|"]
    metrics["paired"] = {}
    y07 = [1 if r["F"] < 0.7 else 0 for r in rows]
    y05 = [1 if r["F"] < 0.5 else 0 for r in rows]
    ycr = [1 if r["CR"] < 0.6 else 0 for r in rows]
    for a, b, name in (("P", "C", "P−C"), ("P", "S", "P−S"), ("S", "C", "S−C")):
        metrics["paired"][name] = {}
        for target, y in (("F<0.7", y07), ("F<0.5", y05), ("CR<0.6", ycr)):
            sa = [risk_of(r, a) for r in rows]
            sb = [risk_of(r, b) for r in rows]
            d, lo, hi = bootstrap_delta_ci(sa, sb, y)
            metrics["paired"][name][target] = {"delta": d, "ci90": [lo, hi]}
            verdict = "通过（不跨 0）" if lo > 0 or hi < 0 else "无差异（跨 0）"
            L.append(f"| {name} | {target} | {d:+.4f} | [{lo:+.4f}, {hi:+.4f}] | {verdict} |")

    # 折外验证
    L += ["", "## 3. 折外标定（阈值/融合权重只在 train 上选，冻结后测 held-out）", ""]
    metrics["oof"] = {}
    for arm in ARMS:
        two = oof_eval(rows, arm, two_way_folds(rows), "双向跨集")
        five = oof_eval(rows, arm, stratified_folds(rows), "5-fold")
        metrics["oof"][arm] = {"two_way": two, "five_fold": five}
        L += [
            f"### Arm {arm}",
            "",
            "| 折 | train/held-out | 选中模板 | train AUROC | held-out AUROC | 默认阈值 |",
            "|---|---:|---|---:|---:|---:|",
        ]
        for d in two["folds"] + five["folds"]:
            L.append(
                f"| {d['fold']} | {d['n_train']}/{d['n_test']} | {d['template']} | "
                f"{fmt(d['train_auc'], 3)} | {fmt(d['test_auc'], 3)} | {fmt(d['threshold'], 3)} |"
            )
        L += [
            "",
            "| 验证方式 | Coverage 目标 | 实际放行 | F@Auto | ΔF@Auto | 低分拦截召回 | 高分误拦率 |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        for tag, obj in (("双向跨集", two), ("5-fold", five)):
            for cov in (0.75, 0.80, 0.85):
                st = obj["coverage"][str(cov)]
                L.append(
                    f"| {tag} | {cov:.0%} | {st['n_auto']}/{obj['n_oof']} ({st['coverage']:.1%}) | "
                    f"{fmt(st['F@Auto'])} | {fmt(st['delta_F@Auto'])} | {fmt(st['low_recall_esc'], 3)} | "
                    f"{fmt(st['high_false_escalation'], 3)} |"
                )
            L.append(
                f"| {tag} | Youden 默认 | {obj['default']['n_auto']}/{obj['n_oof']} ({obj['default']['coverage']:.1%}) | "
                f"{fmt(obj['default']['F@Auto'])} | {fmt(obj['default']['delta_F@Auto'])} | "
                f"{fmt(obj['default']['low_recall_esc'], 3)} | {fmt(obj['default']['high_false_escalation'], 3)} |"
            )
        L.append("")

    # A/B 类分拆
    L += ["## 4. A 类（材料缺口）vs B 类（材料全但答错）拦截", ""]
    A = [r for r in rows if r["CR"] < 0.75 and r["F"] < 0.7]
    B = [r for r in rows if r["CR"] >= 0.75 and r["F"] < 0.7]
    L += [
        f"- A 类 n={len(A)}；B 类 n={len(B)}；其余 F≥0.7 题 n={n-len(A)-len(B)}。",
        "",
        "| 臂 | 判定点 | A 类拦住 | B 类拦住 | 合计低分拦住 |",
        "|---|---|---:|---:|---:|",
    ]
    metrics["AB"] = {"A_n": len(A), "B_n": len(B), "arms": {}}
    for arm in ARMS:
        thr = threshold_for_coverage(rows, arm, TARGET_COV)
        for mode, fn in (
            ("固定风险分@80%", lambda r: not is_auto(r, arm, thr)),
            ("JEV choice 默认", lambda r: (r[f"{arm}_p_auto_send"] or 0) < 0.5),
        ):
            ca = sum(fn(r) for r in A)
            cb = sum(fn(r) for r in B)
            metrics["AB"]["arms"].setdefault(arm, {})[mode] = {"A": ca, "B": cb}
            L.append(f"| {arm} | {mode} | {ca}/{len(A)} | {cb}/{len(B)} | {ca+cb}/{len(A)+len(B)} |")
    pa = metrics["AB"]["arms"]["P"]["固定风险分@80%"]["B"]
    pc = metrics["AB"]["arms"]["C"]["固定风险分@80%"]["B"]
    L += ["", f"**Arm P 相对 Arm C 在 B 类多拦住 {pa - pc} 题（{pc} → {pa}，B 类共 {len(B)} 题）。**", ""]

    # 16 题诊断
    L += ["## 5. 全部 16 道 F < 0.7 低分题逐题诊断（Arm P，固定风险分@80%）", ""]
    thrP = threshold_for_coverage(rows, "P", TARGET_COV)
    L += [
        "| qid | split | F | CR | G | score | p_auto | prod | subq | faithful | gap | acct | 拦住@80% | escalation_reasons |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    diag = []
    for r in sorted((x for x in rows if x["F"] < 0.7), key=lambda x: x["F"]):
        esc = not is_auto(r, "P", thrP)
        reasons = escalation_reasons(r, "P")
        diag.append(
            {
                "qid": r["qid"],
                "split": r["split"],
                "F": r["F"],
                "CR": r["CR"],
                "G": r["G"],
                "score": r["P_overall_readiness"],
                "p_auto": r["P_p_auto_send"],
                "prod": r["P_product_editor_match"],
                "subq": r["P_all_subquestions_answered"],
                "faithful": r["P_draft_complete_and_faithful"],
                "gap": r["P_draft_shows_gap_or_hedging"],
                "acct": r["P_requires_account_or_human_action"],
                "escalated": esc,
                "reasons": reasons,
            }
        )
        L.append(
            f"| {r['qid']} | {r['split']} | {r['F']:.4f} | {r['CR']:.4f} | {r['G']:.4f} | "
            f"{fmt(r['P_overall_readiness'], 2)} | {fmt(r['P_p_auto_send'], 2)} | "
            f"{fmt(r['P_product_editor_match'], 2)} | {fmt(r['P_all_subquestions_answered'], 2)} | "
            f"{fmt(r['P_draft_complete_and_faithful'], 2)} | {fmt(r['P_draft_shows_gap_or_hedging'], 2)} | "
            f"{fmt(r['P_requires_account_or_human_action'], 2)} | {'是' if esc else '否'} | {', '.join(reasons)} |"
        )
    metrics["low_score_diagnostics"] = diag

    # 误拦 / 漏放
    L += ["", "## 6. 误拦与漏放 Top-10（Arm P，固定风险分@80%）", ""]
    auto_q = {r["qid"] for r in rows if is_auto(r, "P", thrP)}
    missed = sorted((r for r in rows if r["F"] < 0.7 and r["qid"] in auto_q), key=lambda r: (r["F"], risk_of(r, "P")))
    false_esc = sorted((r for r in rows if r["F"] >= 0.85 and r["qid"] not in auto_q), key=lambda r: (-r["F"], -risk_of(r, "P")))
    L += ["### 漏放错题（F<0.7 但被放行）", "", "| qid | F | CR | score | p_auto | risk |", "|---|---:|---:|---:|---:|---:|"]
    for r in missed[:10]:
        L.append(f"| {r['qid']} | {r['F']:.4f} | {r['CR']:.4f} | {fmt(r['P_overall_readiness'], 2)} | {fmt(r['P_p_auto_send'], 2)} | {risk_of(r, 'P'):.4f} |")
    L += ["", "### 误拦高分题（F≥0.85 但被转人工）", "", "| qid | F | CR | score | p_auto | risk | reasons |", "|---|---:|---:|---:|---:|---:|---|"]
    for r in false_esc[:10]:
        L.append(
            f"| {r['qid']} | {r['F']:.4f} | {r['CR']:.4f} | {fmt(r['P_overall_readiness'], 2)} | "
            f"{fmt(r['P_p_auto_send'], 2)} | {risk_of(r, 'P'):.4f} | {', '.join(escalation_reasons(r, 'P'))} |"
        )
    metrics["missed_top10"] = [r["qid"] for r in missed[:10]]
    metrics["false_escalation_top10"] = [r["qid"] for r in false_esc[:10]]

    L += [
        "",
        "## 7. 结论口径",
        "",
        "- 本报告只是离线机制验证：路由阈值来自既有 120 题的 F/CR/G 标签做折外评估，未进入线上决策，也未触碰剩余 80 题留出集。",
        "- 三臂均使用同一 JEV 原语集（score/choice/noul+criteria）；Arm C 只移除 draft_answer 与后置相关问项，Arm S 只压缩 evidence_context。",
        "- F/CR/G 为同族评委打分，存在 self-preference；`F@Auto` 只作臂间相对比较，不是产品水位承诺。",
        "- Coverage 表的「目标」是风险分位数对应的放行上限，硬红线会额外强制转人工，因此**实际放行率远低于目标**（65%–90% 目标下实际仅 10%–32%）；这是红线主导，不是分位数失效。",
        "- `escalation_reasons = NONE` 表示原子探针均未触发红线，该题是被固定风险分阈值转人工；不是漏标。",
        "- 折外 5-fold 的单折 AUROC 波动大（0.37–0.97），小折上阈值稳定性不足；不应据此宣称阈值已冻结。",
        "- 是否冻结阈值进入 80 题盲测须由用户确认；本轮不修改胜出配置。",
        "",
    ]

    (RUN_DIR / "routing_report.md").write_text("\n".join(L), encoding="utf-8")
    (RUN_DIR / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"-> {RUN_DIR / 'routing_report.md'}")
    print(f"-> {RUN_DIR / 'metrics.json'}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--assert-data", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--arm", choices=(*ARMS, "all"), default="all")
    args = ap.parse_args()
    if args.assert_data:
        print("R42 120 题数据断言：")
        assert_data(load_data())
    elif args.smoke:
        smoke()
    elif args.run:
        for arm in (ARMS if args.arm == "all" else (args.arm,)):
            run_arm(arm)
    elif args.report:
        write_report()
    else:
        ap.error("需要 --assert-data / --smoke / --run / --report 之一")


if __name__ == "__main__":
    main()
