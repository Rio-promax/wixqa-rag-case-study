"""R45 跑前断言：校验 120 题冻结输入，只读不改任何 jsonl。"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import config as C  # noqa: E402

OUT = C.RUNS_DIR / "45_hetero_rejudge_qwen38_120"
FILES = {
    "p60": C.RUNS_DIR / "37_v4_6_struct_25k_sol_p60/v4_6_struct_25k_sol.jsonl",
    "p60v2": C.RUNS_DIR / "38_p60v2_ab/armB_v4_7_struct_final.jsonl",
    "r0_200": C.RUNS_DIR / "06_R0_rebaseline/r0_ew200.jsonl",
    "armC": C.RUNS_DIR / "42_jev_routing_v2_120/jev_armC_pre_120.jsonl",
}
FROZEN_HASH = [
    C.AGENT_DIR / "agent13/agent.py",
    *sorted((C.RAW_DIR).glob("*")),
]


def load(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.open(encoding="utf-8") if l.strip()]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def main() -> None:
    data = {k: load(v) for k, v in FILES.items()}
    a, b = data["p60"], data["p60v2"]
    qa, qb = {r["qid"] for r in a}, {r["qid"] for r in b}
    r0 = {r["qid"]: r for r in data["r0_200"]}
    armc = {r["qid"]: r for r in data["armC"]}
    errs: list[str] = []

    def ck(cond: bool, msg: str) -> None:
        if not cond:
            errs.append(msg)

    ck(len(a) == 60, f"p60 条数={len(a)} != 60")
    ck(len(b) == 60, f"p60v2 条数={len(b)} != 60")
    ck(len(qa) == 60 and len(qb) == 60, "存在重复 qid")
    ck(not (qa & qb), f"qid 交集非空：{sorted(qa & qb)}")
    ck(len(r0) == 200, f"06-R0 正式题数={len(r0)} != 200")
    ck(len(armc) == 120, f"Arm C 缓存题数={len(armc)} != 120")

    for name, rows in (("p60", a), ("p60v2", b)):
        for r in rows:
            q = r["qid"]
            m = r.get("metrics") or {}
            ck(bool(str(r.get("answer") or "").strip()), f"{name}:{q} answer 为空")
            ck(bool(str(r.get("gold_answer") or "").strip()), f"{name}:{q} gold_answer 为空")
            ck(bool(r.get("contexts")) and all(str(c.get("text") or "").strip() for c in r["contexts"]),
               f"{name}:{q} contexts 为空或含空正文")
            ck(not r.get("error"), f"{name}:{q} error 非空：{r['error']}")
            for key in ("factuality", "context_recall", "groundedness"):
                ck(m.get(key) is not None, f"{name}:{q} 原 metrics.{key} 缺失")
            ck(r.get("judge_model") == "gpt-6.1-sol" and r.get("judge_samples") == 3,
               f"{name}:{q} 原尺子非 gpt-6.1-sol×3")
            ck(q in r0, f"{name}:{q} 不在 06-R0 200 题")
            ck(q in armc, f"{name}:{q} 不在 Arm C 预路由缓存")
            if q in r0:
                rm = r0[q].get("metrics") or {}
                ck(rm.get("factuality") is not None, f"{name}:{q} 06-R0 F 缺失")
                ck(r0[q].get("judge_model") == "qwen3.8-flash" and r0[q].get("judge_samples") == 3,
                   f"{name}:{q} 06-R0 非 qwen3.8-flash×3")
            if q in armc:
                c = armc[q]
                ck(c.get("overall_readiness") is not None, f"{name}:{q} ArmC overall_readiness 缺失")

    src_f = {r["qid"]: (r.get("metrics") or {}).get("factuality") for r in a + b}
    lo = min(src_f, key=lambda q: (src_f[q], q))
    hi = max(src_f, key=lambda q: (src_f[q], q))
    r0_f = [r0[q]["metrics"]["factuality"] for q in r0 if q in (qa | qb)]
    hashes = {str(p.relative_to(C.ROOT)): sha(p) for p in FROZEN_HASH if p.is_file()}

    result = {
        "ok": not errs,
        "errors": errs,
        "n": {"p60": len(a), "p60v2": len(b), "combined": len(qa | qb), "overlap": len(qa & qb),
              "armC": len(armc), "r0_200": len(r0)},
        "smoke_candidates": {"low": lo, "low_F": src_f[lo], "high": hi, "high_F": src_f[hi]},
        "orig_gpt61sol_F_mean": round(sum(src_f.values()) / len(src_f), 6),
        "r0_qwen38_F_mean_120": round(sum(r0_f) / len(r0_f), 6),
        "armC_splits": {s: sum(1 for r in armc.values() if r.get("split") == s)
                        for s in sorted({r.get("split") for r in armc.values()})},
        "frozen_file_sha256_16": hashes,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "preflight.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if errs:
        raise SystemExit(f"PREFLIGHT_ABORT: {len(errs)} 条断言失败")


if __name__ == "__main__":
    main()
