"""R46 质检：检查问答/评委/Arm C jsonl 的 error、缺评、judge_error 与上下文长度。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import config as C  # noqa: E402


def load(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.open(encoding="utf-8") if l.strip()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--main", required=True)
    ap.add_argument("--armc", default="")
    ap.add_argument("--n", type=int, required=True)
    ap.add_argument("--judge", action="store_true", help="主文件应带 qwen3.8-flash F×3/G×3/CR×1")
    args = ap.parse_args()
    rows = load(C.ROOT / args.main)
    errs: list[str] = []
    if len(rows) != args.n:
        errs.append(f"n={len(rows)} != {args.n}")
    for r in rows:
        q = r["qid"]
        if r.get("error"):
            errs.append(f"{q}: error={r['error']}")
        if not str(r.get("answer") or "").strip():
            errs.append(f"{q}: 空答")
        if args.judge:
            m = r.get("metrics") or {}
            for k in ("factuality", "context_recall", "groundedness"):
                if m.get(k) is None:
                    errs.append(f"{q}: 缺评 {k}")
                if "judge_error" in str(m.get(k + "_reason", "")):
                    errs.append(f"{q}: {k} judge_error")
            if not (r.get("judge_model") == "qwen3.8-flash" and r.get("judge_samples") == 3
                    and r.get("judge_g_samples") == 3 and not r.get("judge_skip_cr")):
                errs.append(f"{q}: 评委字段不符")
        texts = [c.get("text", "") for c in r.get("contexts", [])]
        eff = sum(map(len, texts)) + max(0, len(texts) - 1)
        if eff > 22000:
            errs.append(f"{q}: effective_chars={eff} > 22000")
    if args.armc:
        a = load(C.ROOT / args.armc)
        if len(a) != args.n:
            errs.append(f"armC n={len(a)} != {args.n}")
        for r in a:
            if r.get("overall_readiness") is None:
                errs.append(f"{r['qid']}: ArmC readiness 缺失")
    out = {
        "ok": not errs, "errors": errs[:20], "n": len(rows),
        "n_error": sum(1 for r in rows if r.get("error")),
        "n_empty_answer": sum(1 for r in rows if not str(r.get("answer") or "").strip()),
        "n_missing_judge": sum(1 for r in rows if any((r.get("metrics") or {}).get(k) is None
                                                     for k in ("factuality", "context_recall", "groundedness"))),
        "n_judge_error": sum(1 for r in rows if "judge_error" in str(
            ((r.get("metrics") or {}).get("factuality_reason", "")))),
        "max_effective_chars": max((sum(len(c.get("text", "")) for c in r["contexts"]) + max(0, len(r["contexts"]) - 1)
                                   for r in rows), default=0),
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if errs:
        raise SystemExit(f"R46_QC_FAIL: {len(errs)} 项")


if __name__ == "__main__":
    main()
