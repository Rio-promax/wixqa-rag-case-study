"""R47 跑前断言：把三片 v4.7_compact_struct 缓存合成统一 200 题缓存，并做硬校验。

只读 data/raw；不覆盖任何既有缓存 / runs/**/*.jsonl；输出两个新文件：
  data/cache/ctx_v4_7_compact_struct_full200.jsonl
  runs/47_v4_7_qwen37_full200/preflight.json

断言：
  1. raw 200 题 qid 完整且与 expertwritten-0000..0199 一一对齐（数据实际编号从 0000 起）；
  2. probe60 / probe60_v2 / holdout80 三片并集恰为 200，交集为空、无重复；
  3. 三片 v4.7 缓存 qid 与题集逐题一致，diag 冻结预算字段正确；
  4. 每题纯正文 <= 20,000、effective_chars <= 22,000，无正文截断超限；
  5. 冻结文件（agent.py / data/raw/*）sha256-16 记录留档。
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
RUN = C.RUNS_DIR / "47_v4_7_qwen37_full200"
CTX_SPECS = [
    ("probe60", C.RUNS_DIR / "index/probe60.jsonl", C.DATA_DIR / "cache/ctx_v4_7_compact_struct_p60_final.jsonl"),
    ("probe60_v2", C.RUNS_DIR / "index/probe60_v2.jsonl", C.DATA_DIR / "cache/ctx_v4_7_compact_struct_p60v2.jsonl"),
    ("holdout80", C.RUNS_DIR / "index/holdout80.jsonl", C.DATA_DIR / "cache/ctx_v4_7_compact_struct_holdout80.jsonl"),
]
OUT = C.DATA_DIR / "cache/ctx_v4_7_compact_struct_full200.jsonl"


def load(p: Path) -> list[dict]:
    return [json.loads(line) for line in p.open(encoding="utf-8") if line.strip()]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def effective(rec: dict) -> int:
    texts = rec.get("contexts") or []
    return sum(len(t) for t in texts) + max(0, len(texts) - 1)


def main() -> None:
    errors: list[str] = []

    def ck(cond: bool, msg: str) -> None:
        if not cond:
            errors.append(msg)

    raw = load(RAW)
    # raw 文件本身不带 qid 字段，与历史脚本一致按行序生成 expertwritten-0000..0199
    raw_qids = [f"expertwritten-{i:04d}" for i in range(len(raw))]
    expected = [f"expertwritten-{i:04d}" for i in range(200)]
    ck(len(raw) == 200, f"raw 题数={len(raw)} != 200")
    ck(raw_qids == expected, f"raw qid 未按 0000..0199 顺序完整对齐：首={raw_qids[:2]} 末={raw_qids[-2:]}")
    ck(len(set(raw_qids)) == 200, "raw 存在重复 qid")

    merged: dict[str, dict] = {}
    slice_stats: dict[str, dict] = {}
    for name, idx_path, ctx_path in CTX_SPECS:
        idx = load(idx_path)
        rows = load(ctx_path)
        iq = [r["qid"] for r in idx]
        cq = [r["qid"] for r in rows]
        ck(len(iq) == len(rows), f"{name}: 题集 {len(iq)} != 缓存 {len(rows)}")
        ck(iq == cq, f"{name}: qid 顺序与题集不一致")
        ck(not (set(cq) & set(merged)), f"{name}: 与已并入分片存在 qid 重叠")
        bodies, effs = [], []
        for r in rows:
            q = r["qid"]
            diag = r.get("diag") or {}
            body = int(diag.get("v47_body_chars") or 0)
            bodies.append(body)
            effs.append(effective(r))
            ck(body <= 20000, f"{q}: 正文 {body} > 20,000")
            ck(effs[-1] <= 22000, f"{q}: effective {effs[-1]} > 22,000")
            ck(diag.get("v47_body_budget") == 20000, f"{q}: 正文预算字段不符")
            ck(diag.get("v47_max_effective_chars") == 22000, f"{q}: 有效字符上限字段不符")
            ck(len(r.get("items") or []) == len(r.get("contexts") or []), f"{q}: items/contexts 数量不一致")
            ck(all(t.startswith("[Doc ") for t in r["contexts"][1:]), f"{q}: Doc 边界格式异常")
            ck(r["contexts"][0].startswith("=== Candidate Documents ===\n[Doc 1] "), f"{q}: 目录头缺失")
            merged[q] = {
                "qid": q, "items": r["items"], "contexts": r["contexts"],
                "n_segments": r["n_segments"], "diag": diag,
            }
        slice_stats[name] = {
            "n": len(rows), "first": iq[0], "last": iq[-1],
            "max_body_chars": max(bodies), "max_effective_chars": max(effs),
            "avg_body_chars": round(sum(bodies) / len(bodies), 1),
            "avg_effective_chars": round(sum(effs) / len(effs), 1),
            "n_over_22k": sum(1 for x in effs if x > 22000),
        }

    ck(len(merged) == 200, f"合并后题数={len(merged)} != 200")
    ck(set(merged) == set(raw_qids), "合并后 qid 与 raw 200 题不完全一致")
    ck(set(merged) == {f"expertwritten-{i:04d}" for i in range(200)}, "合并后 qid 集合异常")

    result = {
        "ok": not errors,
        "errors": errors[:20],
        "n": {"raw": len(raw), "merged": len(merged), "unique": len(set(merged))},
        "qid_range_actual": [raw_qids[0], raw_qids[-1]],
        "qid_range_note": "用户消息写 0001..0200；数据实际为 0000..0199（与 AGENTS.md 数据契约一致），按 raw 实际编号校验",
        "slices": slice_stats,
        "ctx": {
            "max_body_chars": max(s["max_body_chars"] for s in slice_stats.values()),
            "max_effective_chars": max(s["max_effective_chars"] for s in slice_stats.values()),
            "n_over_22k": sum(s["n_over_22k"] for s in slice_stats.values()),
        },
        "frozen_sha256_16": {
            str(p.relative_to(C.ROOT)): sha(p)
            for p in [C.AGENT_DIR / "agent13/agent.py", *sorted(C.RAW_DIR.glob("*"))]
            if p.is_file()
        },
        "out": str(OUT.relative_to(C.ROOT)),
    }
    RUN.mkdir(parents=True, exist_ok=True)
    if errors:
        (RUN / "preflight.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        raise SystemExit("R47_PREFLIGHT_ABORT: " + "; ".join(errors[:10]))

    if OUT.exists():
        existing = load(OUT)
        ck(existing == [merged[q] for q in raw_qids], "已有 full200 缓存与重新合并结果不一致（拒绝覆盖）")
        if errors:
            raise SystemExit("R47_PREFLIGHT_ABORT: 已有缓存不一致")
        print(f"[ctx] 复用并逐字段校验既有 {OUT.name}")
    else:
        with OUT.open("w", encoding="utf-8") as fh:
            for q in raw_qids:
                fh.write(json.dumps(merged[q], ensure_ascii=False) + "\n")
        print(f"[ctx] 新建 {OUT.relative_to(C.ROOT)}")

    (RUN / "preflight.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
