"""R47 断点补跑合并：主 run + 同参 retry → *_final.jsonl（只读原文件，绝不覆盖）。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))


def load(p: Path) -> dict[str, dict]:
    return {r["qid"]: r for r in (json.loads(line) for line in p.open(encoding="utf-8") if line.strip())}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--main", required=True)
    ap.add_argument("--retry", action="append", default=[], help="可多次指定同参补跑文件")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    qids = [f"expertwritten-{i:04d}" for i in range(200)]
    main = load(ROOT / args.main)
    retries = [load(ROOT / p) for p in args.retry]
    errors: list[str] = []
    bad = [q for q, r in main.items() if r.get("error") or not str(r.get("answer") or "").strip()]
    for i, retry in enumerate(retries):
        extra = set(retry) - set(bad)
        if extra:
            errors.append(f"retry[{i}] 含非失败 qid: {sorted(extra)[:5]}")
    if set(main) - set(qids) or set(qids) - set(main):
        errors.append(f"主 run qid 不齐: 缺 {sorted(set(qids) - set(main))[:5]} / 多 {sorted(set(main) - set(qids))[:5]}")
    final = dict(main)
    for retry in retries:
        final.update(retry)
    for q in qids:
        r = final.get(q)
        if r is None:
            errors.append(f"缺题 {q}")
        elif r.get("error") or not str(r.get("answer") or "").strip():
            errors.append(f"{q} 仍失败: {r.get('error', '')[:60]}")
        elif r.get("truncated"):
            errors.append(f"{q}: trunc")
    if errors:
        raise SystemExit("R47_MERGE_ABORT: " + "; ".join(errors[:10]))
    out = ROOT / args.out
    if out.exists():
        raise SystemExit(f"拒绝覆盖已存在文件：{out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for q in qids:
            fh.write(json.dumps(final[q], ensure_ascii=False) + "\n")
    print(json.dumps({"main_bad": bad, "n_retry_files": len(retries), "n_final": len(qids),
                      "out": str(out.relative_to(ROOT))}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
