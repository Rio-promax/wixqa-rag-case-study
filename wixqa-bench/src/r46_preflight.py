"""R46 跑前断言：从 200 题中剔除 probe60 与 probe60_v2，冻结 holdout80 题集。

只读 data/raw 与既有 runs；若 runs/index/holdout80.jsonl 不存在则新建，存在则逐字段校验一致。
任何断言失败即 SystemExit，不产生半截题集。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import config as C  # noqa: E402

RAW = C.RAW_DIR / "wixqa_expertwritten.jsonl"
P60 = C.RUNS_DIR / "index/probe60.jsonl"
P60V2 = C.RUNS_DIR / "index/probe60_v2.jsonl"
R0 = C.RUNS_DIR / "06_R0_rebaseline/r0_ew200.jsonl"
OUT = C.RUNS_DIR / "index/holdout80.jsonl"
RUN = C.RUNS_DIR / "46_holdout80_final"


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def qid_of(idx: int) -> str:
    return f"expertwritten-{idx:04d}"


def main() -> None:
    raw = load(RAW)
    used = load(P60) + load(P60V2)
    r0 = load(R0)
    errs: list[str] = []

    def ck(cond: bool, msg: str) -> None:
        if not cond:
            errs.append(msg)

    ck(len(raw) == 200, f"raw 题数={len(raw)} != 200")
    ck(len(load(P60)) == 60, "probe60 题数 != 60")
    ck(len(load(P60V2)) == 60, "probe60_v2 题数 != 60")
    ck(len(r0) == 200, f"06-R0 题数={len(r0)} != 200")

    used_ids = {r["qid"] for r in used}
    ck(len(used_ids) == 120, f"probe60/probe60_v2 并集={len(used_ids)} != 120（有重叠）")
    ck(not ({r["qid"] for r in load(P60)} & {r["qid"] for r in load(P60V2)}), "probe60 与 probe60_v2 qid 交集非空")

    r0_map = {r["qid"]: r for r in r0}
    rows = []
    for idx, rec in enumerate(raw):
        qid = qid_of(idx)
        if qid in used_ids:
            continue
        m0 = (r0_map.get(qid) or {}).get("metrics") or {}
        rows.append({
            "qid": qid,
            "idx": idx,
            "r0_f": m0.get("factuality"),
            "n_gold": len(rec.get("article_ids") or []),
        })

    qids = [r["qid"] for r in rows]
    qset = set(qids)
    ck(len(rows) == 80, f"holdout80 条数={len(rows)} != 80")
    ck(len(qset) == 80, "holdout80 存在重复 qid")
    ck(not (qset & {r["qid"] for r in load(P60)}), f"与 probe60 交集非空: {sorted(qset & {r['qid'] for r in load(P60)})}")
    ck(not (qset & {r["qid"] for r in load(P60V2)}), f"与 probe60_v2 交集非空: {sorted(qset & {r['qid'] for r in load(P60V2)})}")
    ck(qset <= set(r0_map), f"不在 06-R0 的 qid: {sorted(qset - set(r0_map))}")
    ck(all(r["r0_f"] is not None for r in rows), "holdout80 存在 06-R0 F 缺失")
    ck(qids == sorted(qids), "holdout80 qid 未按 idx 升序")

    if OUT.exists():
        existing = load(OUT)
        ck(existing == rows, "已存在 holdout80.jsonl 且与重新推导结果不一致（拒绝覆盖）")
    else:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        with OUT.open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    hashes = {str(p.relative_to(C.ROOT)): sha(p) for p in [C.AGENT_DIR / "agent13/agent.py", *sorted(C.RAW_DIR.glob("*"))] if p.is_file()}
    result = {
        "ok": not errs,
        "errors": errs,
        "n": {"raw": len(raw), "probe60": 60, "probe60_v2": 60, "holdout80": len(rows),
              "overlap_probe60": len(qset & {r["qid"] for r in load(P60)}),
              "overlap_probe60_v2": len(qset & {r["qid"] for r in load(P60V2)}),
              "in_r0": sum(1 for q in qids if q in r0_map)},
        "first_last": [qids[0], qids[-1]],
        "r0_qwen38_F_mean_80": round(sum(r["r0_f"] for r in rows) / len(rows), 6),
        "frozen_file_sha256_16": hashes,
        "out": str(OUT.relative_to(C.ROOT)),
    }
    RUN.mkdir(parents=True, exist_ok=True)
    (RUN / "preflight.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if errs:
        raise SystemExit("R46_PREFLIGHT_ABORT: " + "; ".join(errs[:10]))


if __name__ == "__main__":
    main()
