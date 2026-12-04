"""R47 质检：err / 空答 / 缺评 / judge_error / trunc / effective_chars / 评委字段。

冻结评委口径为 qwen3.8-flash F×3 / G×1 / CR×1（--g-samples 1，未 skip CR）。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))


def load(p: Path) -> list[dict]:
    return [json.loads(line) for line in p.open(encoding="utf-8") if line.strip()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--main", required=True, help="相对项目根路径")
    ap.add_argument("--n", type=int, required=True)
    ap.add_argument("--qids-file", default="", help="可选：限定 qid 集合")
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    rows = load(ROOT / args.main)
    errs: list[str] = []
    if len(rows) != args.n:
        errs.append(f"n={len(rows)} != {args.n}")
    if args.qids_file:
        want = [x.strip() for x in (ROOT / args.qids_file).read_text(encoding="utf-8").splitlines() if x.strip()]
        if [r["qid"] for r in rows] != want:
            errs.append("qid 与 qids-file 不一致")
    if len({r["qid"] for r in rows}) != len(rows):
        errs.append("存在重复 qid")
    for r in rows:
        q = r["qid"]
        if r.get("error"):
            errs.append(f"{q}: error={r['error'][:80]}")
        if not str(r.get("answer") or "").strip():
            errs.append(f"{q}: 空答")
        if r.get("truncated"):
            errs.append(f"{q}: trunc")
        if args.judge:
            m = r.get("metrics") or {}
            for k in ("factuality", "context_recall", "groundedness"):
                if m.get(k) is None:
                    errs.append(f"{q}: 缺评 {k}")
                if "judge_error" in str(m.get(k + "_reason", "")):
                    errs.append(f"{q}: {k} judge_error")
            if not (r.get("judge_model") == "qwen3.8-flash" and r.get("judge_samples") == 3
                    and r.get("judge_g_samples") == 1 and not r.get("judge_skip_cr")):
                errs.append(f"{q}: 评委字段不符 {r.get('judge_model')}/{r.get('judge_samples')}/"
                            f"{r.get('judge_g_samples')}/{r.get('judge_skip_cr')}")
        texts = [c.get("text", "") for c in r.get("contexts", [])]
        eff = sum(map(len, texts)) + max(0, len(texts) - 1)
        if eff > 22000:
            errs.append(f"{q}: effective_chars={eff} > 22000")

    out = {
        "ok": not errs,
        "errors": errs[:30],
        "n": len(rows),
        "n_error": sum(1 for r in rows if r.get("error")),
        "n_empty_answer": sum(1 for r in rows if not str(r.get("answer") or "").strip()),
        "n_trunc": sum(1 for r in rows if r.get("truncated")),
        "n_missing_judge": sum(1 for r in rows if any((r.get("metrics") or {}).get(k) is None
                                                      for k in ("factuality", "context_recall", "groundedness"))),
        "n_judge_error": sum(1 for r in rows if "judge_error" in str(
            ((r.get("metrics") or {}).get("factuality_reason", "")))),
        "max_effective_chars": max((sum(len(c.get("text", "")) for c in r["contexts"])
                                    + max(0, len(r["contexts"]) - 1) for r in rows), default=0),
        "avg_prompt_chars": sum(r.get("prompt_chars", 0) for r in rows) / len(rows) if rows else 0,
        "avg_total_tokens": sum(r["usage"]["total_tokens"] for r in rows) / len(rows) if rows else 0,
        "avg_latency_ms": sum(r["latency_ms"]["total"] for r in rows) / len(rows) if rows else 0,
    }
    text = json.dumps(out, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        p = ROOT / args.out
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    print(text)
    if errs:
        raise SystemExit(f"R47_QC_FAIL: {len(errs)} 项")


if __name__ == "__main__":
    main()
