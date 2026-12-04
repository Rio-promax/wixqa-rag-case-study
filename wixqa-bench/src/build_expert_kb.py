"""从历史评测记录中提取疑难杂症，构建专家库（Expert KB）及 BAAI/bge-m3 向量索引。

默认从 R45（probe60 + probe60_v2 共 120 题开发集，qwen3.8-flash 异构评委）中筛选历史疑难杂症：
- 默认筛选条件：factuality < 0.7 或 retrieval_hit < 1.0（共 17 题）
- 答案来源：data/raw/wixqa_expertwritten.jsonl 中的专家金标答案（gold_answer）及金标文章 ID
- 向量存储：优先复用 data/cache/qvec_bge_m3.jsonl（1024 维），缺失时调用 SiliconFlow BAAI/bge-m3 补算，
  并做 L2 归一化后存为 float32 矩阵（expert_kb_vecs.f32），与 expert_kb.jsonl 行对齐。

用法：
    python src/build_expert_kb.py
    python src/build_expert_kb.py --max-f 0.7 --include-miss --out-dir data/expert_kb
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config as C  # noqa: E402
import embed_bge_m3 as E  # noqa: E402

DEFAULT_SOURCE_RUNS = [
    C.RUNS_DIR / "45_hetero_rejudge_qwen38_120" / "r37_p60_qwen38.jsonl",
    C.RUNS_DIR / "45_hetero_rejudge_qwen38_120" / "r38b_p60v2_qwen38.jsonl",
]
DEFAULT_OUT_DIR = C.DATA_DIR / "expert_kb"
DEFAULT_QVEC_CACHE = C.CACHE_DIR / "qvec_bge_m3.jsonl"


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_raw_gold() -> dict[str, dict]:
    raw_path = C.RAW_DIR / "wixqa_expertwritten.jsonl"
    rows = load_jsonl(raw_path)
    return {row["question"]: row for row in rows}


def load_qvec_cache(path: Path) -> dict[str, list[float]]:
    if not path.exists():
        return {}
    return {row["q"]: row["v"] for row in load_jsonl(path)}


def classify_hard_reasons(metrics: dict, max_f: float, include_miss: bool) -> list[str]:
    reasons: list[str] = []
    f_score = float(metrics.get("factuality", 1.0))
    cr_score = float(metrics.get("context_recall", 1.0))
    hit_score = float(metrics.get("retrieval_hit", 1.0))
    if f_score < 0.5:
        reasons.append("severe_low_factuality")
    elif f_score < max_f:
        reasons.append("low_factuality")
    if include_miss and hit_score < 1.0:
        reasons.append("retrieval_miss")
    if cr_score < 0.5 and f_score < max_f:
        reasons.append("low_context_recall")
    return reasons


def build_expert_kb(
    source_runs: list[Path],
    out_dir: Path,
    max_f: float = 0.7,
    include_miss: bool = True,
    embed_model: str = E.DEFAULT_MODEL,
) -> dict:
    raw_by_q = load_raw_gold()
    qvec_cache = load_qvec_cache(DEFAULT_QVEC_CACHE)

    records_by_qid: dict[str, dict] = {}
    for run_path in source_runs:
        if not run_path.exists():
            raise FileNotFoundError(f"找不到历史运行记录: {run_path}")
        run_label = f"{run_path.parent.name}/{run_path.name}"
        for row in load_jsonl(run_path):
            metrics = row.get("metrics") or {}
            reasons = classify_hard_reasons(metrics, max_f=max_f, include_miss=include_miss)
            if not reasons:
                continue
            qid = row["qid"]
            question = row["question"]
            gold_row = raw_by_q.get(question, {})
            expert_answer = row.get("gold_answer") or gold_row.get("answer") or ""
            gold_article_ids = row.get("gold_article_ids") or gold_row.get("article_ids") or []
            if not expert_answer:
                raise ValueError(f"{qid} 缺少专家金标答案，无法入库")

            if qid not in records_by_qid:
                records_by_qid[qid] = {
                    "qid": qid,
                    "question": question,
                    "expert_answer": expert_answer,
                    "gold_article_ids": gold_article_ids,
                    "hard_reasons": reasons,
                    "source_runs": [run_label],
                    "historical_metrics": {
                        "factuality": metrics.get("factuality"),
                        "context_recall": metrics.get("context_recall"),
                        "groundedness": metrics.get("groundedness"),
                        "retrieval_hit": metrics.get("retrieval_hit"),
                        "retrieval_recall": metrics.get("retrieval_recall"),
                    },
                }
            else:
                existing = records_by_qid[qid]
                if run_label not in existing["source_runs"]:
                    existing["source_runs"].append(run_label)
                for r in reasons:
                    if r not in existing["hard_reasons"]:
                        existing["hard_reasons"].append(r)

    records = sorted(records_by_qid.values(), key=lambda x: x["qid"])
    if not records:
        raise ValueError("未筛选出任何疑难杂症记录，请检查筛选条件")

    missing_qs = [rec["question"] for rec in records if rec["question"] not in qvec_cache]
    if missing_qs:
        key = E.load_key()
        new_vecs = E.embed_batch(missing_qs, key, E.DEFAULT_BASE, embed_model)
        for q, v in zip(missing_qs, new_vecs):
            qvec_cache[q] = v

    vecs = np.array([qvec_cache[rec["question"]] for rec in records], dtype=np.float32)
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    vecs = vecs / np.maximum(norms, 1e-12)

    out_dir.mkdir(parents=True, exist_ok=True)
    kb_path = out_dir / "expert_kb.jsonl"
    vec_path = out_dir / "expert_kb_vecs.f32"
    meta_path = out_dir / "expert_kb.meta.json"

    with kb_path.open("w", encoding="utf-8") as f:
        for idx, rec in enumerate(records):
            row = {"kb_id": idx, **rec}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    vecs.tofile(vec_path)
    meta = {
        "count": len(records),
        "dim": int(vecs.shape[1]),
        "dtype": "float32",
        "normalized": True,
        "embed_model": embed_model,
        "max_f": max_f,
        "include_miss": include_miss,
        "source_runs": [str(p.relative_to(C.ROOT)) for p in source_runs],
        "cache_hits": len(records) - len(missing_qs),
        "api_embedded": len(missing_qs),
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def main() -> None:
    ap = argparse.ArgumentParser(description="构建历史疑难杂症专家库及向量索引")
    ap.add_argument("--runs", nargs="*", default=[str(p) for p in DEFAULT_SOURCE_RUNS], help="历史评测 jsonl 路径列表")
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR), help="专家库输出目录")
    ap.add_argument("--max-f", type=float, default=0.7, help="Factuality 低于该阈值视为疑难杂症")
    ap.add_argument("--no-miss", action="store_true", help="不把 retrieval_hit < 1.0 单独纳入疑难杂症")
    ap.add_argument("--embed-model", default=E.DEFAULT_MODEL, help="问题向量化模型")
    args = ap.parse_args()

    meta = build_expert_kb(
        source_runs=[Path(p) for p in args.runs],
        out_dir=Path(args.out_dir),
        max_f=args.max_f,
        include_miss=not args.no_miss,
        embed_model=args.embed_model,
    )
    print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
