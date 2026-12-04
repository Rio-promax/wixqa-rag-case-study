"""专家库向量路由器（Expert KB Router）。

在问题进入标准 RAG / 生成链路之前，先与专家库（data/expert_kb/）中的历史疑难杂症问题做向量相似度匹配：
- 若最高余弦相似度 >= threshold：直接命中专家库路由（route = "EXPERT_KB"），返回专家验证答案与来源文章 ID；
- 否则：放行进入常规 RAG 检索与生成链路（route = "RAG_PIPELINE"）。

用法：
    python src/expert_router.py --query "How can I rename web links?"
    python src/expert_router.py --query "How do I change my menu link name in Wix?" --threshold 0.85
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config as C  # noqa: E402
import embed_bge_m3 as E  # noqa: E402

DEFAULT_KB_DIR = C.DATA_DIR / "expert_kb"
DEFAULT_THRESHOLD = 0.85


@dataclass
class ExpertMatch:
    kb_id: int
    qid: str
    question: str
    expert_answer: str
    gold_article_ids: list[str]
    hard_reasons: list[str]
    similarity: float


@dataclass
class ExpertRouteResult:
    route: str  # "EXPERT_KB" | "RAG_PIPELINE"
    hit: bool
    threshold: float
    top_similarity: float
    matched: ExpertMatch | None
    candidates: list[ExpertMatch]
    latency_ms: float

    def to_dict(self) -> dict:
        return asdict(self)


class ExpertKBRouter:
    """基于余弦相似度的专家库前置路由器。"""

    def __init__(
        self,
        kb_dir: Path | str = DEFAULT_KB_DIR,
        threshold: float = DEFAULT_THRESHOLD,
        qvec_cache_path: Path | str | None = C.CACHE_DIR / "qvec_bge_m3.jsonl",
    ) -> None:
        self.kb_dir = Path(kb_dir)
        self.threshold = float(threshold)

        kb_path = self.kb_dir / "expert_kb.jsonl"
        vec_path = self.kb_dir / "expert_kb_vecs.f32"
        meta_path = self.kb_dir / "expert_kb.meta.json"
        if not kb_path.exists() or not vec_path.exists() or not meta_path.exists():
            raise FileNotFoundError(
                f"专家库文件不完整（请先运行 python src/build_expert_kb.py）: {self.kb_dir}"
            )

        self.meta = json.loads(meta_path.read_text(encoding="utf-8"))
        self.records = [
            json.loads(line)
            for line in kb_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        dim = int(self.meta["dim"])
        vecs = np.fromfile(vec_path, dtype=np.float32).reshape(len(self.records), dim)
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        self.vecs = vecs / np.maximum(norms, 1e-12)
        self.embed_model = str(self.meta.get("embed_model", E.DEFAULT_MODEL))

        self._qcache: dict[str, np.ndarray] = {}
        if qvec_cache_path is not None:
            cache_p = Path(qvec_cache_path)
            if cache_p.exists():
                for line in cache_p.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    row = json.loads(line)
                    v = np.array(row["v"], dtype=np.float32)
                    self._qcache[row["q"]] = v / max(float(np.linalg.norm(v)), 1e-12)

    def _embed_query(self, question: str) -> np.ndarray:
        if question in self._qcache:
            return self._qcache[question]
        key = E.load_key()
        raw_vec = E.embed_batch([question], key, E.DEFAULT_BASE, self.embed_model)[0]
        v = np.array(raw_vec, dtype=np.float32)
        v = v / max(float(np.linalg.norm(v)), 1e-12)
        self._qcache[question] = v
        return v

    def route(
        self,
        question: str,
        query_vec: list[float] | np.ndarray | None = None,
        threshold: float | None = None,
        top_k: int = 3,
    ) -> ExpertRouteResult:
        t0 = time.perf_counter()
        thresh = self.threshold if threshold is None else float(threshold)

        if query_vec is not None:
            q_vec = np.asarray(query_vec, dtype=np.float32)
            q_vec = q_vec / max(float(np.linalg.norm(q_vec)), 1e-12)
        else:
            q_vec = self._embed_query(question)

        sims = self.vecs @ q_vec
        k = min(max(1, top_k), len(self.records))
        top_indices = np.argsort(-sims)[:k]

        candidates: list[ExpertMatch] = []
        for idx in top_indices:
            rec = self.records[int(idx)]
            candidates.append(
                ExpertMatch(
                    kb_id=int(rec["kb_id"]),
                    qid=rec["qid"],
                    question=rec["question"],
                    expert_answer=rec["expert_answer"],
                    gold_article_ids=list(rec.get("gold_article_ids", [])),
                    hard_reasons=list(rec.get("hard_reasons", [])),
                    similarity=float(sims[int(idx)]),
                )
            )

        best = candidates[0]
        hit = best.similarity >= thresh
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return ExpertRouteResult(
            route="EXPERT_KB" if hit else "RAG_PIPELINE",
            hit=hit,
            threshold=thresh,
            top_similarity=best.similarity,
            matched=best if hit else None,
            candidates=candidates,
            latency_ms=latency_ms,
        )


def main() -> None:
    ap = argparse.ArgumentParser(description="专家库向量路由测试 CLI")
    ap.add_argument("--query", required=True, help="输入用户问题")
    ap.add_argument("--kb-dir", default=str(DEFAULT_KB_DIR), help="专家库目录")
    ap.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD, help="命中阈值")
    ap.add_argument("--top-k", type=int, default=3, help="返回候选数")
    args = ap.parse_args()

    router = ExpertKBRouter(kb_dir=args.kb_dir, threshold=args.threshold)
    res = router.route(args.query, top_k=args.top_k)
    print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
