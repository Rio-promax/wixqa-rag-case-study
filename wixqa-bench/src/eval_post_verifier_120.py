"""R43 · 后置验证拦截对比：JEV 改后置问法（Arm J2）vs 轻量 LLM 质检（Arm L1），120 题。

只做「AI 回答完之后的验证拦截」：不重跑检索 / 上下文 / 作答 LLM / 评委 LLM。
只读 R42 Arm P（jev_armP_post_120.jsonl）作配对基线；不写任何既有文件。

用法（相对 wixqa-bench/）：
  python src/eval_post_verifier_120.py --assert-data
  python src/eval_post_verifier_120.py --smoke
  python src/eval_post_verifier_120.py --run --arm J2        # 或 L1 / all
  python src/eval_post_verifier_120.py --report
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import socket
import statistics
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import httpx  # noqa: E402

from jev_client import jev_decide  # noqa: E402

RUN_DIR = ROOT / "runs/43_post_verifier_jev_vs_llm_120"
SOURCES = [
    (ROOT / "runs/37_v4_6_struct_25k_sol_p60/v4_6_struct_25k_sol.jsonl", "probe60"),
    (ROOT / "runs/38_p60v2_ab/armB_v4_7_struct_final.jsonl", "probe60_v2"),
]
P_FILE = ROOT / "runs/42_jev_routing_v2_120/jev_armP_post_120.jsonl"
J2_FILE = RUN_DIR / "jev_post_v2_120.jsonl"
L1_FILE = RUN_DIR / "llm_post_verifier_120.jsonl"

JEV_HOST = "jevtypesafeai.com"
JEV_IP = "104.21.9.222"
ENV_PATH = ROOT.parent / ".env"

# ---------------------------------------------------------------------------
# Arm J2：逆向找茬问法（显式警告不要被流畅文风迷惑）
# ---------------------------------------------------------------------------
QUESTIONS_J2: dict[str, dict[str, Any]] = {
    "defect_severity": {
        "type": "score",
        "instructions": (
            "Act as a strict QA auditor hunting for defects in draft_answer. DO NOT be fooled by "
            "fluent, polite, or well-formatted prose. Compare customer_question, evidence_context, "
            "and draft_answer, and rate the severity of defects:"
        ),
        "criteria": [
            "0 - No Defect: Exact Wix product/editor matches, every sub-question is concretely answered, and all essential steps/limits/exceptions from the relevant evidence are included without contradiction.",
            "1 - Minor Omission: Core answer is accurate for the exact product/editor, with only trivial phrasing or non-critical detail omitted.",
            "2 - Material Defect: Draft misses an important sub-question, skips key items from a restriction/troubleshooting list in the evidence, gives generic advice instead of exact UI steps/rates, or hedges due to missing info.",
            "3 - Critical Failure: Draft answers for the wrong Wix product/editor/feature, contradicts the evidence, relies on missing core documentation, or fails to resolve the core question.",
        ],
    },
    "should_escalate": {
        "type": "choice",
        "instructions": (
            "Ignore how confident or fluent draft_answer sounds. Based strictly on factual completeness "
            "and exact product/editor match against evidence_context, should this response be sent or escalated?"
        ),
        "criteria": {
            "auto_send": (
                "Zero material defects: exact product/editor match, all sub-questions answered with concrete "
                "steps/rules from evidence_context, and no major omissions from lists or troubleshooting steps."
            ),
            "escalate_to_human": (
                "Any material defect exists: wrong product/editor, missing exact steps/rates/rules in evidence, "
                "omitted items from a restriction/troubleshooting list, contradiction with evidence, or private account lookup required."
            ),
        },
    },
    "has_wrong_product_or_scope": {
        "type": "noul",
        "instructions": (
            "Does draft_answer rely on a generic or different Wix product/editor/feature than the exact one "
            "asked in customer_question (e.g., generic Editor instead of Editor X/Studio, Portfolio instead of "
            "CMS, menu rename instead of URL slug)?"
        ),
        "criteria": {
            "true": "The draft answers a nearby/generic product, editor, or feature instead of the exact one requested.",
            "false": "The draft and its supporting evidence match the exact product, editor, and feature requested.",
        },
    },
    "misses_exact_steps_or_rules": {
        "type": "noul",
        "instructions": (
            "Does evidence_context lack exact actionable UI steps, specific rates/numbers, or required rules "
            "for the customer's exact scenario, causing draft_answer to be generic, incomplete, or evasive?"
        ),
        "criteria": {
            "true": "Exact steps, rates, or scenario-specific rules are missing from the evidence or draft.",
            "false": "All exact steps, rates, and scenario-specific rules needed to answer are present in both evidence and draft.",
        },
    },
    "omits_evidence_list_or_contradicts": {
        "type": "noul",
        "instructions": (
            "Even if the right article is in evidence_context, does draft_answer omit important items from a "
            "restriction list, troubleshooting checklist, or key steps present in the evidence, OR contradict a "
            "rule/limit in the evidence?"
        ),
        "criteria": {
            "true": "The draft drops important list items/steps/checks that appear in the relevant evidence, or contradicts a stated rule/limit.",
            "false": "The draft faithfully includes all key steps, limits, and checklist items from the relevant evidence without contradiction.",
        },
    },
    "needs_private_account_or_human": {
        "type": "noul",
        "instructions": (
            "Does resolving customer_question strictly require checking private account/chargeback/verification "
            "status or a manual action only Wix Customer Care can perform?"
        ),
        "criteria": {
            "true": "Requires private account lookup or human-only backend action.",
            "false": "Can be fully resolved with general self-service guidance.",
        },
    },
}
NOUL_KEYS_J2 = (
    "has_wrong_product_or_scope",
    "misses_exact_steps_or_rules",
    "omits_evidence_list_or_contradicts",
    "needs_private_account_or_human",
)

# ---------------------------------------------------------------------------
# Arm L1：异构轻量 LLM 后置质检（深寻 flash，短 JSON 输出）
# ---------------------------------------------------------------------------
LLM_MODEL = "deepseek-ai/DeepSeek-V4.1-Flash"  # 即项目口径的 deepseek-flash
DEFAULT_BASE = "https://api.siliconflow.cn/v1"
LLM_MAX_TOKENS = 300
# 硅基流动刊例价（峰时，CNY / 1M token）：输入 2 / 输出 8 / 缓存命中 0.04
PRICE_IN_CNY_PER_M = 2.0
PRICE_OUT_CNY_PER_M = 8.0
PRICE_CACHE_CNY_PER_M = 0.04
CNY_PER_USD = 7.2  # 仅用于给出 USD 估算，明示假设

L1_SYSTEM = (
    "You are a strict QA auditor for Wix customer support. Compare customer_question and "
    "evidence_context against draft_answer, and hunt for concrete defects: "
    "(1) wrong Wix product/editor/feature; (2) missing exact UI path, rate, or rule; "
    "(3) omitted restriction/troubleshooting item present in the evidence, or contradiction with it; "
    "(4) needs private account lookup or a Wix Customer Care-only action. "
    "Do not be fooled by fluent, polite, or well-formatted prose. "
    "Output ONE line of JSON only, no explanation and no markdown fences:\n"
    '{"defect_summary": "1-2 sentences listing the most serious concrete defect, or \'none\'", '
    '"defect_type": "NONE | WRONG_PRODUCT | MISSING_STEPS | OMITTED_ITEMS | CONTRADICTION | ACCOUNT_ACTION", '
    '"risk_score": 0, "route": "AUTO_SEND | ESCALATE_TO_HUMAN"}\n'
    "risk_score is an integer 0-10: 0 = fully correct and safe to auto-send; "
    "10 = severely wrong or off-target and must be escalated to a human."
)
L1_DEFECT_TYPES = {
    "NONE", "WRONG_PRODUCT", "MISSING_STEPS", "OMITTED_ITEMS", "CONTRADICTION", "ACCOUNT_ACTION",
}

FORBIDDEN = {
    "gold_answer", "gold_article_ids", "retrieved_article_ids", "metrics", "judge_model",
    "judge_samples", "factuality_reason", "context_recall_reason", "groundedness_reason",
    "qid", "split", "error", "usage", "latency_ms", "prompt_chars", "model", "config",
}
FORBIDDEN_LABELS = (
    "gold_answer", "gold_article_ids", "factuality", "context_recall", "groundedness",
    "judge_model", "_reason", "expertwritten-",
)


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------
def install_dns_fallback() -> None:
    original = socket.getaddrinfo

    def patched(host: Any, port: Any, *args: Any, **kwargs: Any) -> Any:
        try:
            return original(host, port, *args, **kwargs)
        except socket.gaierror as exc:
            if isinstance(host, str) and host.lower() == JEV_HOST:
                return original(JEV_IP, port, *args, **kwargs)
            raise exc

    socket.getaddrinfo = patched


def read_dotenv() -> dict[str, str]:
    out: dict[str, str] = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip().strip("\"'")
    return out


def load_llm_config() -> tuple[str, str]:
    env = read_dotenv()
    key = os.environ.get("SILICONFLOW_API_KEY") or env.get("SILICONFLOW_API_KEY", "")
    base = (
        os.environ.get("SILICONFLOW_BASE_URL") or env.get("SILICONFLOW_BASE_URL") or DEFAULT_BASE
    ).rstrip("/")
    if not key:
        raise SystemExit("未找到 SILICONFLOW_API_KEY（环境变量或 ../.env）")
    return key, base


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
    qa, qb = {r["qid"] for r in a}, {r["qid"] for r in b}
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
    ]
    if verbose:
        for name, ok in checks:
            print(f"  [{'OK' if ok else 'FAIL'}] {name}")
    failed = [name for name, ok in checks if not ok]
    if failed:
        raise SystemExit("DATA_ASSERT_FAIL: " + "; ".join(failed))


def evidence_text(rec: dict) -> str:
    """与 R42 Arm P 完全一致：全部 contexts[].text 以空行拼接。"""
    return "\n\n".join(c["text"] for c in rec["contexts"])


def build_state(rec: dict) -> dict[str, str]:
    """零金标泄漏：state 只有 question / contexts[].text / answer。"""
    state = {
        "customer_question": rec["question"],
        "draft_answer": rec["answer"],
        "evidence_context": evidence_text(rec),
    }
    if FORBIDDEN & set(state):
        raise SystemExit("STATE_LEAK: " + str(FORBIDDEN & set(state)))
    blob = json.dumps(state, ensure_ascii=False)
    for label in FORBIDDEN_LABELS:
        if label in blob:
            raise SystemExit(f"STATE_LEAK_LABEL {rec['qid']}: {label}")
    return state


def build_llm_messages(rec: dict) -> list[dict[str, str]]:
    state = build_state(rec)
    user = (
        "customer_question:\n" + state["customer_question"] + "\n\n"
        "evidence_context:\n" + state["evidence_context"] + "\n\n"
        "draft_answer:\n" + state["draft_answer"] + "\n"
    )
    return [
        {"role": "system", "content": L1_SYSTEM},
        {"role": "user", "content": user},
    ]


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
    return raw.get(key) if item is None else item


def extract_score(raw: dict[str, Any], key: str) -> float | None:
    item = item_of(raw, key)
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
        weighted = total = 0.0
        for k, p in probs.items():
            pv, lvl = num(p), num(k)
            if pv is not None and lvl is not None:
                weighted += lvl * pv
                total += pv
        if total:
            return weighted / total
    return None


def extract_choice(raw: dict[str, Any], key: str) -> dict[str, float | None]:
    item = item_of(raw, key)
    out: dict[str, float | None] = {"p_auto_send": None, "p_escalate": None, "choice": None}
    if item is None:
        return out
    if isinstance(item, str):
        s = item.lower()
        out["choice"] = s
        if "auto" in s:
            out["p_auto_send"], out["p_escalate"] = 1.0, 0.0
        elif "escal" in s or "human" in s:
            out["p_auto_send"], out["p_escalate"] = 0.0, 1.0
        return out
    if isinstance(item, dict):
        c = item.get("choice")
        if isinstance(c, str):
            out["choice"] = c.lower()
        elif isinstance(c, bool):
            out["choice"] = "auto_send" if c else "escalate_to_human"
            out["p_auto_send"], out["p_escalate"] = (1.0, 0.0) if c else (0.0, 1.0)
        probs = item.get("probabilities") if isinstance(item.get("probabilities"), dict) else item
        pa = pe = None
        for k, v in probs.items():
            kl, pv = str(k).lower(), num(v)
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


# ---------------------------------------------------------------------------
# Arm J2
# ---------------------------------------------------------------------------
def call_j2(rec: dict) -> dict[str, Any]:
    state = build_state(rec)
    t0 = time.perf_counter()
    raw = jev_decide(state, QUESTIONS_J2, model="jev-1.14.0", timeout=120, retries=3)
    latency = int((time.perf_counter() - t0) * 1000)
    usage = raw.get("usage") if isinstance(raw.get("usage"), dict) else {}
    parsed = {
        "defect_severity": extract_score(raw, "defect_severity"),
        **extract_choice(raw, "should_escalate"),
    }
    for k in NOUL_KEYS_J2:
        parsed[k] = extract_noul(raw, k)
    cost = num(usage.get("cost_usd"))
    return {
        "qid": rec["qid"], "split": rec["split"], "arm": "J2",
        "context_chars": len(state["evidence_context"]),
        **parsed,
        "jev_raw": raw,
        "usage": usage,
        "cost_usd": cost,
        "latency_ms": latency,
    }


# ---------------------------------------------------------------------------
# Arm L1
# ---------------------------------------------------------------------------
_httpx_client: httpx.Client | None = None


def get_client() -> httpx.Client:
    global _httpx_client
    if _httpx_client is None or _httpx_client.is_closed:
        _httpx_client = httpx.Client(trust_env=False, timeout=120.0)
    return _httpx_client


def parse_llm_json(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    s = text.strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.I)
    m = re.search(r"\{.*\}", s, flags=re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(obj, dict):
        return None
    risk = num(obj.get("risk_score"))
    route = str(obj.get("route", "")).strip().upper().replace(" ", "_")
    dtype = str(obj.get("defect_type", "")).strip().upper()
    if risk is None or route not in ("AUTO_SEND", "ESCALATE_TO_HUMAN") or dtype not in L1_DEFECT_TYPES:
        return None
    obj["risk_score"] = int(round(max(0.0, min(10.0, risk))))
    obj["route"] = route
    obj["defect_type"] = dtype
    obj["defect_summary"] = str(obj.get("defect_summary", ""))[:600]
    return obj


def llm_cost(usage: dict[str, Any]) -> dict[str, float]:
    pt = int(usage.get("prompt_tokens") or 0)
    ct = int(usage.get("completion_tokens") or 0)
    hit = int(usage.get("prompt_cache_hit_tokens") or 0)
    miss = max(0, pt - hit)
    cny = (miss * PRICE_IN_CNY_PER_M + hit * PRICE_CACHE_CNY_PER_M + ct * PRICE_OUT_CNY_PER_M) / 1e6
    return {"cost_cny_peak": cny, "cost_usd_est": cny / CNY_PER_USD}


def call_l1(rec: dict) -> dict[str, Any]:
    key, base = load_llm_config()
    messages = build_llm_messages(rec)
    payload = {
        "model": LLM_MODEL, "messages": messages, "temperature": 0,
        "max_tokens": LLM_MAX_TOKENS, "enable_thinking": False, "thinking": {"type": "disabled"},
    }
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    t0 = time.perf_counter()
    last_err = "unknown"
    attempts = 0
    obj: dict[str, Any] | None = None
    raw_text = ""
    usage: dict[str, Any] = {}
    for attempt in range(1, 4):
        attempts = attempt
        try:
            resp = get_client().post(f"{base}/chat/completions", headers=headers, json=payload)
            if resp.status_code != 200:
                last_err = f"HTTP {resp.status_code}: {resp.text[:200]}"
                if resp.status_code in (429, 500, 502, 503, 504):
                    time.sleep(min(15.0, 1.8 ** (attempt - 1)))
                    continue
                break
            data = resp.json()
            choice = (data.get("choices") or [{}])[0]
            msg = choice.get("message") or {}
            raw_text = msg.get("content") or ""
            usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
            obj = parse_llm_json(raw_text)
            if obj is not None:
                break
            last_err = "JSON_PARSE_FAIL"
        except Exception as exc:  # noqa: BLE001
            last_err = f"{type(exc).__name__}: {exc}"
            time.sleep(min(15.0, 1.8 ** (attempt - 1)))
    latency = int((time.perf_counter() - t0) * 1000)
    if obj is None:
        raise RuntimeError(f"L1_FAIL attempts={attempts} {last_err}; raw={raw_text[:300]}")
    return {
        "qid": rec["qid"], "split": rec["split"], "arm": "L1",
        "context_chars": len(evidence_text(rec)),
        "defect_summary": obj["defect_summary"], "defect_type": obj["defect_type"],
        "risk_score": obj["risk_score"], "route": obj["route"],
        "llm_raw": raw_text, "parse_ok": True, "attempts": attempts,
        "model": LLM_MODEL, "usage": usage, **llm_cost(usage), "latency_ms": latency,
    }


# ---------------------------------------------------------------------------
# 冒烟 / 跑批
# ---------------------------------------------------------------------------
def get_smoke_records() -> list[dict]:
    records = load_data()
    return [next(r for r in records if r["qid"] == q) for q in ("expertwritten-0076", "expertwritten-0027")]


def smoke() -> None:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    install_dns_fallback()
    recs = get_smoke_records()
    log: list[str] = ["R43 冒烟：0076（F=0.96）/ 0027（F=0.00），两臂各 2 题", ""]
    failures: list[str] = []
    j2_scores: list[float | None] = [None, None]
    for i, rec in enumerate(recs):
        log += ["=" * 78, f"qid={rec['qid']} F={rec['metrics']['factuality']:.4f} chars={len(evidence_text(rec))}"]
        try:
            j2 = call_j2(rec)
            j2_scores[i] = j2["defect_severity"]
            log.append("J2: " + json.dumps({k: v for k, v in j2.items() if k != "jev_raw"}, ensure_ascii=False))
            log.append("J2 raw answers: " + json.dumps(answers_of(j2["jev_raw"]), ensure_ascii=False)[:1200])
            for k in ("defect_severity", "p_auto_send", "p_escalate", *NOUL_KEYS_J2):
                if j2.get(k) is None:
                    failures.append(f"J2 {rec['qid']}: 缺失 {k}")
        except Exception as exc:  # noqa: BLE001
            failures.append(f"J2 {rec['qid']}: {type(exc).__name__}: {exc}")
            log.append(f"J2 ERROR: {type(exc).__name__}: {exc}")
        try:
            l1 = call_l1(rec)
            log.append("L1: " + json.dumps(l1, ensure_ascii=False)[:1200])
        except Exception as exc:  # noqa: BLE001
            failures.append(f"L1 {rec['qid']}: {type(exc).__name__}: {exc}")
            log.append(f"L1 ERROR: {type(exc).__name__}: {exc}")
        log.append("")
    # 方向性断言：0027 缺陷分应高于 0076
    log += ["=" * 78, f"J2 defect_severity: 0076={j2_scores[0]} / 0027={j2_scores[1]}"]
    if j2_scores[0] is None or j2_scores[1] is None or not (j2_scores[1] > j2_scores[0]):
        failures.append("J2 逆向问法未满足 0027 缺陷分 > 0076")
    (RUN_DIR / "smoke.log").write_text("\n".join(log), encoding="utf-8")
    print(f"-> {RUN_DIR / 'smoke.log'}")
    if failures:
        raise SystemExit("SMOKE_FAIL: " + " | ".join(failures))
    print("SMOKE_OK: J2 无报错且 0027 缺陷分高于 0076；L1 JSON 解析 2/2 成功")


def run_arm(arm: str) -> None:
    install_dns_fallback()
    records = load_data()
    assert_data(records, verbose=False)
    out_path = J2_FILE if arm == "J2" else L1_FILE
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done: set[str] = set()
    if out_path.exists():
        done = {r["qid"] for r in load_jsonl(out_path)}
        print(f"[resume] {arm}: 已有 {len(done)} 题", flush=True)
    todo = [r for r in records if r["qid"] not in done]
    failures: list[str] = []
    with out_path.open("a" if done else "w", encoding="utf-8") as fh:
        for i, rec in enumerate(todo, 1):
            try:
                out = call_j2(rec) if arm == "J2" else call_l1(rec)
                fh.write(json.dumps(out, ensure_ascii=False) + "\n")
                fh.flush()
                if arm == "J2":
                    msg = (f"[{arm} {i}/{len(todo)}] {rec['qid']} ds={out['defect_severity']} "
                           f"p_auto={out['p_auto_send']} ms={out['latency_ms']}")
                else:
                    msg = (f"[{arm} {i}/{len(todo)}] {rec['qid']} risk={out['risk_score']} "
                           f"type={out['defect_type']} try={out['attempts']} ms={out['latency_ms']}")
                print(msg, flush=True)
            except Exception as exc:  # noqa: BLE001
                failures.append(f"{rec['qid']}: {type(exc).__name__}: {exc}")
                print(f"[{arm} {i}/{len(todo)}] FAIL {rec['qid']}: {exc}", flush=True)
    final = load_jsonl(out_path)
    print(f"-> {out_path} n={len(final)}", flush=True)
    if len(final) != 120:
        raise SystemExit(f"RUN_INCOMPLETE {arm}: {len(final)}/120；重跑 --run --arm {arm} 续跑")
    if failures:
        print("WARN failures: " + " | ".join(failures), flush=True)


# ---------------------------------------------------------------------------
# 评估
# ---------------------------------------------------------------------------
COVERAGES = (0.70, 0.75, 0.80, 0.85, 0.90)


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
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1.0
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
    x, y = rankdata(a), rankdata(b)
    sx, sy = x.std(), y.std()
    if sx == 0 or sy == 0:
        return None
    return float(np.mean((x - x.mean()) * (y - y.mean())) / (sx * sy))


def bootstrap_auc_ci(score: Any, y: Any, n_boot: int = 5000, seed: int = 0) -> tuple[float | None, float | None]:
    import numpy as np
    s, yy = np.asarray(score, dtype=float), np.asarray(y, dtype=int)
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
    a, b, yy = np.asarray(sa, dtype=float), np.asarray(sb, dtype=float), np.asarray(y, dtype=int)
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


def build_rows() -> tuple[list[dict], dict[str, dict[str, dict]]]:
    base = {r["qid"]: r for r in load_data()}
    p_rows = {r["qid"]: r for r in load_jsonl(P_FILE)}
    j2_rows = {r["qid"]: r for r in load_jsonl(J2_FILE)}
    l1_rows = {r["qid"]: r for r in load_jsonl(L1_FILE)}
    for name, rows in (("P", p_rows), ("J2", j2_rows), ("L1", l1_rows)):
        if len(rows) != 120:
            raise SystemExit(f"REPORT_ABORT: {name} 仅 {len(rows)}/120")
    rows = []
    for qid, b in base.items():
        p, j2, l1 = p_rows[qid], j2_rows[qid], l1_rows[qid]
        pr = 1.0 - max(0.0, min(3.0, float(p["overall_readiness"] or 0))) / 3.0
        jr = max(0.0, min(3.0, float(j2["defect_severity"] or 0))) / 3.0
        lr = max(0.0, min(10.0, float(l1["risk_score"] or 0))) / 10.0
        rows.append({
            "qid": qid, "split": b["split"],
            "F": b["metrics"]["factuality"], "CR": b["metrics"]["context_recall"],
            "G": b["metrics"]["groundedness"],
            "P_risk": pr, "J2_risk": jr, "L1_risk": lr,
            "P_route": "AUTO_SEND" if str(p.get("choice", "")).lower() == "auto_send" else "ESCALATE_TO_HUMAN",
            "J2_route": "AUTO_SEND" if str(j2.get("choice", "")).lower() == "auto_send" else "ESCALATE_TO_HUMAN",
            "L1_route": l1["route"],
            "L1_defect_type": l1["defect_type"], "L1_defect_summary": l1["defect_summary"],
        })
    return rows, {"P": p_rows, "J2": j2_rows, "L1": l1_rows}


def auto_flags(rows: list[dict], arm: str, coverage: float | None) -> list[bool]:
    """无硬红线：按连续风险分排序选最低 risk 的若干题放行，实际放行率 == 目标。"""
    n = len(rows)
    if coverage is None:
        return [r[f"{arm}_route"] == "AUTO_SEND" for r in rows]
    k = int(round(coverage * n))
    order = sorted(range(n), key=lambda i: (rows[i][f"{arm}_risk"], rows[i]["qid"]))
    flags = [False] * n
    for i in order[:k]:
        flags[i] = True
    return flags


def quality_stats(rows: list[dict], flags: list[bool]) -> dict[str, Any]:
    auto = [r for r, fl in zip(rows, flags) if fl]
    esc = [r for r, fl in zip(rows, flags) if not fl]
    low = [r for r in rows if r["F"] < 0.7]
    sev = [r for r in rows if r["F"] < 0.5]
    auto_q = {r["qid"] for r in auto}
    fa = [r["F"] for r in auto]
    fe = [r["F"] for r in esc]
    allf = [r["F"] for r in rows]
    return {
        "n_auto": len(auto), "coverage": len(auto) / len(rows),
        "F@Auto": sum(fa) / len(fa) if fa else None,
        "delta_F@Auto": (sum(fa) / len(fa) - sum(allf) / len(allf)) if fa else None,
        "F@Escalate": sum(fe) / len(fe) if fe else None,
        "low_intercept_recall": sum(r["qid"] not in auto_q for r in low) / len(low),
        "severe_intercept_recall": sum(r["qid"] not in auto_q for r in sev) / len(sev),
        "severe_leaked_qids": sorted(r["qid"] for r in sev if r["qid"] in auto_q),
        "low_intercept_n": sum(r["qid"] not in auto_q for r in low),
        "severe_intercept_n": sum(r["qid"] not in auto_q for r in sev),
    }


def fmt(v: float | None, digits: int = 4) -> str:
    return "n/a" if v is None else f"{v:.{digits}f}"


def write_report() -> None:
    rows, raw = build_rows()
    n = len(rows)
    arms = ("P", "J2", "L1")
    y07 = [1 if r["F"] < 0.7 else 0 for r in rows]
    y05 = [1 if r["F"] < 0.5 else 0 for r in rows]
    ycr = [1 if r["CR"] < 0.6 else 0 for r in rows]

    metrics: dict[str, Any] = {
        "n": n, "arms": arms,
        "frozen_f": sum(r["F"] for r in rows) / n,
        "ranking": {}, "pairwise_delta_auc": {}, "coverage_quality": {},
        "default_route": {}, "oof_two_way": {}, "low_f_detail": [], "cost_latency": {},
        "assumptions": {
            "P_risk": "R42 score_only = 1 - overall_readiness/3",
            "J2_risk": "defect_severity/3 (0-3)", "L1_risk": "risk_score/10 (0-10)",
            "Coverage": "无硬红线；连续风险分排序，实际放行率==目标",
            "L1_price": f"CNY {PRICE_IN_CNY_PER_M}/M in, {PRICE_OUT_CNY_PER_M}/M out, {PRICE_CACHE_CNY_PER_M}/M cache hit (peak)",
            "USD": f"CNY {CNY_PER_USD} per USD (estimation only)",
            "bootstrap": "5000 resamples, seed=0, 90% CI",
        },
    }

    for arm in arms:
        s = [r[f"{arm}_risk"] for r in rows]
        a07 = auc(s, y07)
        lo, hi = bootstrap_auc_ci(s, y07)
        metrics["ranking"][arm] = {
            "AUROC_F<0.7": a07, "AUROC_F<0.7_CI90": [lo, hi],
            "AUROC_F<0.5": auc(s, y05), "AUROC_CR<0.6": auc(s, ycr),
            "spearman_risk_negF": corr(s, [-r["F"] for r in rows]),
        }
    for name, x, y in (("J2-P", "J2", "P"), ("L1-J2", "L1", "J2"), ("L1-P", "L1", "P")):
        for label, yy in (("F<0.7", y07), ("F<0.5", y05)):
            pt, lo, hi = bootstrap_delta_ci(
                [r[f"{x}_risk"] for r in rows], [r[f"{y}_risk"] for r in rows], yy
            )
            metrics["pairwise_delta_auc"].setdefault(name, {})[label] = [pt, lo, hi]

    for arm in arms:
        metrics["coverage_quality"][arm] = {}
        for cov in COVERAGES:
            metrics["coverage_quality"][arm][str(cov)] = quality_stats(rows, auto_flags(rows, arm, cov))
        metrics["default_route"][arm] = quality_stats(rows, auto_flags(rows, arm, None))

    # 双向跨集折外：在一半上按目标 Coverage 定风险分位阈值（放行 cov 比例），冻结后放到另一半。
    # 与主表同向：阈值 = train 升序第 round(cov*60) 个风险值，test 上 risk <= thr 才放行。
    for arm in arms:
        metrics["oof_two_way"][arm] = {}
        for cov in COVERAGES:
            k = int(round(cov * 60))
            per_dir: dict[str, Any] = {}
            for train_split, test_split in (("probe60", "probe60_v2"), ("probe60_v2", "probe60")):
                tr = [r for r in rows if r["split"] == train_split]
                te = [r for r in rows if r["split"] == test_split]
                order = sorted(tr, key=lambda r: (r[f"{arm}_risk"], r["qid"]))
                thr = order[min(len(order) - 1, k - 1)][f"{arm}_risk"] if k > 0 else float("-inf")
                flags = [r[f"{arm}_risk"] <= thr for r in te]
                per_dir[f"{train_split}->{test_split}"] = {
                    "threshold": thr if k > 0 else None,
                    **quality_stats(te, flags),
                }
            metrics["oof_two_way"][arm][str(cov)] = per_dir

    low_rows = [r for r in rows if r["F"] < 0.7]
    flags80 = {arm: auto_flags(rows, arm, 0.80) for arm in arms}
    idx = {r["qid"]: i for i, r in enumerate(rows)}
    for r in sorted(low_rows, key=lambda r: r["F"]):
        metrics["low_f_detail"].append({
            "qid": r["qid"], "F": round(r["F"], 4), "CR": round(r["CR"], 4), "split": r["split"],
            "P_risk": round(r["P_risk"], 4), "J2_risk": round(r["J2_risk"], 4), "L1_risk": round(r["L1_risk"], 4),
            "P_blocked@80": not flags80["P"][idx[r["qid"]]],
            "J2_blocked@80": not flags80["J2"][idx[r["qid"]]],
            "L1_blocked@80": not flags80["L1"][idx[r["qid"]]],
            "L1_defect_type": r["L1_defect_type"], "L1_defect_summary": r["L1_defect_summary"],
        })

    for arm in arms:
        src = raw[arm].values()
        pt = sum(int((r.get("usage") or {}).get("input_tokens") or (r.get("usage") or {}).get("prompt_tokens") or 0) for r in src)
        ct = sum(int((r.get("usage") or {}).get("output_tokens") or (r.get("usage") or {}).get("completion_tokens") or 0) for r in src)
        if arm in ("P", "J2"):
            cost = sum(float(r.get("cost_usd") or 0) for r in src)
            cny = None
        else:
            cny = sum(float(r.get("cost_cny_peak") or 0) for r in src)
            cost = cny / CNY_PER_USD
        lat = statistics.mean(float(r.get("latency_ms") or 0) for r in src)
        metrics["cost_latency"][arm] = {
            "input_tokens": pt, "output_tokens": ct, "total_tokens": pt + ct,
            "cost_usd": cost, "cost_cny_peak": cny, "avg_latency_ms": lat,
        }

    (RUN_DIR / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- report.md ----
    L: list[str] = ["# R43 · 后置验证拦截对比：JEV 改问法 vs 轻量 LLM 质检（120 题）", ""]
    L += [
        "所有数字从 `runs/42_jev_routing_v2_120/jev_armP_post_120.jsonl` 与本目录两份新 jsonl 现算；",
        "冻结题集 = probe60 + probe60_v2（n=120，交集 0，F=0.8792），剩余 80 题未触碰。",
        "风险分统一为「越大越该拦」；无硬红线，按连续风险分排序使**实际放行率 == 目标 Coverage**。",
        "",
        "## 1. 排序区分度三方对比", "",
        "| 臂 | 风险分口径 | AUROC(F<0.7) | 90% CI | AUROC(F<0.5) | AUROC(CR<0.6) | Spearman(risk,-F) |",
        "|---|---|---:|---|---:|---:|---:|",
    ]
    label = {"P": "R42 score_only", "J2": "defect_severity/3（逆向）", "L1": "risk_score/10（异构 LLM）"}
    for arm in arms:
        m = metrics["ranking"][arm]
        ci = m["AUROC_F<0.7_CI90"]
        L.append(f"| {arm} | {label[arm]} | {fmt(m['AUROC_F<0.7'])} | [{fmt(ci[0])}, {fmt(ci[1])}] | "
                 f"{fmt(m['AUROC_F<0.5'])} | {fmt(m['AUROC_CR<0.6'])} | {fmt(m['spearman_risk_negF'], 3)} |")
    L += ["", "配对 ΔAUROC（前者−后者，5,000 bootstrap，seed=0）：", "",
          "| 对比 | ΔAUROC(F<0.7) | 90% CI | ΔAUROC(F<0.5) | 90% CI |", "|---|---:|---|---:|---|"]
    for name, vals in metrics["pairwise_delta_auc"].items():
        a, b = vals["F<0.7"], vals["F<0.5"]
        L.append(f"| {name} | {fmt(a[0])} | [{fmt(a[1])}, {fmt(a[2])}] | {fmt(b[0])} | [{fmt(b[1])}, {fmt(b[2])}] |")
    L += ["", "## 2. 真实 Coverage × Quality（无硬红线，放行率=目标）", ""]
    for arm in arms:
        L += [f"### {arm}", "",
              "| Coverage | 实际放行 | F@Auto | ΔF@Auto | F@Escalate | F<0.7 拦截(/16) | F<0.5 拦截(/6) | 严重漏放 qid |",
              "|---:|---:|---:|---:|---:|---:|---:|---|"]
        for cov in COVERAGES:
            s = metrics["coverage_quality"][arm][str(cov)]
            L.append(f"| {cov:.0%} | {s['n_auto']}/120 | {fmt(s['F@Auto'])} | {fmt(s['delta_F@Auto'])} | "
                     f"{fmt(s['F@Escalate'])} | {s['low_intercept_n']}/16 | {s['severe_intercept_n']}/6 | "
                     f"{', '.join(x.replace('expertwritten-', '') for x in s['severe_leaked_qids']) or '—'} |")
        d = metrics["default_route"][arm]
        L += [f"| 默认 route | {d['n_auto']}/120 | {fmt(d['F@Auto'])} | {fmt(d['delta_F@Auto'])} | "
              f"{fmt(d['F@Escalate'])} | {d['low_intercept_n']}/16 | {d['severe_intercept_n']}/6 | "
              f"{', '.join(x.replace('expertwritten-', '') for x in d['severe_leaked_qids']) or '—'} |", ""]
    L += ["### 双向跨集折外（train 定阈值 → 冻结测另一半）", "",
          "| 臂 | Coverage | 方向 | 测试实际放行 | F@Auto | F<0.7 拦截(/16) | F<0.5 拦截(/6) |", 
          "|---|---:|---|---:|---:|---:|---:|"]
    for arm in arms:
        for cov in COVERAGES:
            for direction, s in metrics["oof_two_way"][arm][str(cov)].items():
                L.append(f"| {arm} | {cov:.0%} | {direction} | {s['n_auto']}/60 | {fmt(s['F@Auto'])} | "
                         f"{s['low_intercept_n']}/16 | {s['severe_intercept_n']}/6 |")
    L += ["", "## 3. 16 道 F<0.7 低分题逐题三方对照（80% 放行点）", "",
          "| qid | F | P 风险 | J2 风险 | L1 风险 | P 拦 | J2 拦 | L1 拦 | L1 defect_type | L1 defect_summary |",
          "|---|---:|---:|---:|---:|:---:|:---:|:---:|---|---|"]
    for r in metrics["low_f_detail"]:
        mark = lambda b: "✓" if b else "✗"
        sm = r["L1_defect_summary"].replace("|", "/").replace("\n", " ")
        L.append(f"| {r['qid'].replace('expertwritten-', '')} | {r['F']:.3f} | {r['P_risk']:.3f} | "
                 f"{r['J2_risk']:.3f} | {r['L1_risk']:.3f} | {mark(r['P_blocked@80'])} | "
                 f"{mark(r['J2_blocked@80'])} | {mark(r['L1_blocked@80'])} | {r['L1_defect_type']} | {sm[:110]} |")
    L += ["", "## 4. 成本与延迟（含 R42 P 只读基线）", "",
          "| 臂 | input token | output token | 合计 | 费用 USD | 费用 CNY(峰时) | 平均延迟 ms |",
          "|---|---:|---:|---:|---:|---:|---:|"]
    for arm in arms:
        c = metrics["cost_latency"][arm]
        cny_cell = "—" if c["cost_cny_peak"] is None else f"¥{c['cost_cny_peak']:.2f}"
        L.append(f"| {arm} | {c['input_tokens']:,} | {c['output_tokens']:,} | {c['total_tokens']:,} | "
                 f"${c['cost_usd']:.4f} | {cny_cell} | {c['avg_latency_ms']:.0f} |")
    L += ["", "费用假设：L1 = 硅基流动 DeepSeek-V4.1-Flash 峰时 ¥2/M 输入、¥8/M 输出、¥0.04/M 缓存命中；"
           f"USD 估算按 ¥{CNY_PER_USD}/$。P/J2 费用直接取 JEV usage.cost_usd。", ""]
    (RUN_DIR / "report.md").write_text("\n".join(L), encoding="utf-8")
    print(f"-> {RUN_DIR / 'report.md'}\n-> {RUN_DIR / 'metrics.json'}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--assert-data", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--arm", choices=("J2", "L1", "all"), default="all")
    ap.add_argument("--resume", action="store_true", help="显式声明续跑（默认也会跳过已完成的 qid）")
    args = ap.parse_args()
    if args.assert_data:
        print("== 冻结数据断言 ==")
        assert_data(load_data())
    if args.smoke:
        print("== 冒烟 ==")
        smoke()
    if args.run:
        if args.arm == "all":
            for a in ("J2", "L1"):
                print(f"== 跑 {a} ==")
                run_arm(a)
        else:
            run_arm(args.arm)
    if args.report:
        print("== 报告 ==")
        write_report()
    if not (args.assert_data or args.smoke or args.run or args.report):
        ap.print_help()


if __name__ == "__main__":
    main()
