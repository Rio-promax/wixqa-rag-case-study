"""WixQA 数据加载 + 切块 + 检索。

三个子集：expertwritten / simulated / synthetic
知识库：wix_kb_corpus（6221 篇，字段 id / url / contents / article_type）

注意：QA 里的 answer 绝对不能进知识库，否则就是答案泄漏。
"""
from __future__ import annotations

import hashlib
import json
import pickle
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import config as C

QA_SUBSETS = {
    "expertwritten": "wixqa_expertwritten",
    "simulated": "wixqa_simulated",
    "synthetic": "wixqa_synthetic",
}
KB_CONFIG = "wix_kb_corpus"

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


# --------------------------------------------------------------------------- #
# 加载
# --------------------------------------------------------------------------- #
def _load_hf(config_name: str):
    """从 HuggingFace 拉取。网络不通时请手动下载 jsonl 到 data/raw/。"""
    from datasets import load_dataset

    ds = load_dataset("Wix/WixQA", config_name)
    # 实际发布里三个 QA 子集都只有 train 一个 split，但代码对 test 也兼容
    split = "test" if "test" in ds else next(iter(ds))
    return ds[split]


def _load_local(config_name: str) -> list[dict] | None:
    """本地兜底：data/raw/<config>/<config>.jsonl 或 data/raw/<config>.jsonl"""
    for p in (
        C.RAW_DIR / config_name / f"{config_name}.jsonl",
        C.RAW_DIR / f"{config_name}.jsonl",
    ):
        if p.exists():
            with p.open(encoding="utf-8") as f:
                return [json.loads(line) for line in f if line.strip()]
    return None


def _load_any(config_name: str) -> list[dict]:
    local = _load_local(config_name)
    if local is not None:
        return local
    try:
        ds = _load_hf(config_name)
        rows = [dict(r) for r in ds]
        # 顺手缓存一份，下次不依赖网络
        out = C.RAW_DIR / f"{config_name}.jsonl"
        with out.open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        return rows
    except Exception as e:  # noqa: BLE001
        raise SystemExit(
            f"无法加载 {config_name}：{e}\n"
            f"请手动下载后放到 {C.RAW_DIR}/{config_name}.jsonl\n"
            f"数据集地址：https://huggingface.co/datasets/Wix/WixQA"
        ) from e


def load_qa(subset: str) -> list[dict]:
    """返回 [{'qid','question','answer','article_ids'}]"""
    if subset not in QA_SUBSETS:
        raise ValueError(f"subset 必须是 {list(QA_SUBSETS)}，收到 {subset}")
    rows = _load_any(QA_SUBSETS[subset])
    out = []
    for i, r in enumerate(rows):
        out.append(
            {
                "qid": str(r.get("id") or r.get("qid") or f"{subset}-{i:04d}"),
                "question": r["question"].strip(),
                "answer": (r.get("answer") or "").strip(),
                "article_ids": list(r.get("article_ids") or []),
            }
        )
    return out


def load_kb() -> dict[str, dict]:
    """返回 {article_id: {'url','contents','article_type'}}"""
    rows = _load_any(KB_CONFIG)
    return {
        str(r["id"]): {
            "url": r.get("url", ""),
            "contents": (r.get("contents") or "").strip(),
            "article_type": r.get("article_type", "article"),
        }
        for r in rows
    }


# --------------------------------------------------------------------------- #
# 切块
# --------------------------------------------------------------------------- #
@dataclass
class Chunk:
    article_id: str
    seq: int
    text: str
    url: str = ""

    @property
    def key(self) -> str:
        return f"{self.article_id}#{self.seq}"


def _split_paragraphs(text: str) -> list[str]:
    parts = re.split(r"\n\s*\n", text)
    return [p.strip() for p in parts if p.strip()]


def chunk_articles(
    kb: dict[str, dict], size: int = C.CHUNK_SIZE, overlap: int = C.CHUNK_OVERLAP
) -> list[Chunk]:
    """按段落贪心打包到 size 字符，块间保留 overlap 字符。确定性算法，可复现。"""
    chunks: list[Chunk] = []
    step = max(1, size - overlap)
    for aid, art in kb.items():
        paras = _split_paragraphs(art["contents"]) or [art["contents"]]
        buf = ""
        for p in paras:
            if len(buf) + len(p) + 1 <= size:
                buf = f"{buf}\n{p}" if buf else p
                continue
            if buf:
                chunks.append(Chunk(aid, len(chunks), buf, art["url"]))
            # 单段超长，硬切
            if len(p) > size:
                for s in range(0, len(p), step):
                    piece = p[s : s + size]
                    if piece.strip():
                        chunks.append(Chunk(aid, len(chunks), piece.strip(), art["url"]))
                buf = ""
            else:
                buf = p
        if buf:
            chunks.append(Chunk(aid, len(chunks), buf, art["url"]))
    return chunks


# --------------------------------------------------------------------------- #
# 检索器
# --------------------------------------------------------------------------- #
class _BaseRetriever:
    """共同的"按文章聚合"逻辑。

    直接用 chunk 排 top-k 会让 5 个名额被同一篇文章的多块占满（实测常见），
    而 WixQA 论文检索的是 top-5 **文章**。所以这里先把 chunk 分数按 article_id
    取 max，选出 k 篇不同的文章，再取每篇最好的 per_article 块。
    """

    chunks: list[Chunk]
    k: int
    per_article: int = 2

    def _scores(self, query: str):
        raise NotImplementedError

    def search(self, query: str) -> list[Chunk]:
        """扁平返回，兼容旧接口。"""
        return [c for group in self.search_docs(query) for c in group]

    def search_docs(self, query: str) -> list[list[Chunk]]:
        import numpy as np

        scores = np.asarray(self._scores(query), dtype="float64")
        order = scores.argsort()[::-1]

        best: dict[str, float] = {}
        for i in order:
            aid = self.chunks[i].article_id
            if aid not in best:
                best[aid] = scores[i]
            if len(best) >= self.k:
                break

        kept = set(best)
        per: dict[str, list[tuple[float, Chunk]]] = {a: [] for a in kept}
        for i in order:
            c = self.chunks[i]
            if c.article_id in per and len(per[c.article_id]) < self.per_article:
                per[c.article_id].append((scores[i], c))
        ranked = sorted(kept, key=lambda a: -best[a])
        return [[c for _, c in sorted(per[a], key=lambda t: -t[0])] for a in ranked]


class BM25Retriever(_BaseRetriever):
    """纯 Python，无 GPU 无 faiss，可复现论文里的 BM25 基线。"""

    name = "bm25"

    def __init__(self, chunks: list[Chunk], k: int = C.TOP_K, per_article: int = 2):
        from rank_bm25 import BM25Okapi

        self.chunks = chunks
        self.k = k
        self.per_article = per_article
        self._corpus = [tokenize(c.text) for c in chunks]
        self._bm25 = BM25Okapi(self._corpus)

    def _scores(self, query: str):
        return self._bm25.get_scores(tokenize(query))


class DenseRetriever(_BaseRetriever):
    """OpenAI embedding + numpy 余弦相似度。不用 faiss，省掉一个编译依赖。"""

    name = "dense"

    def __init__(
        self,
        chunks: list[Chunk],
        k: int = C.TOP_K,
        model: str = C.EMBED_MODEL,
        per_article: int = 2,
    ):
        import numpy as np

        self.chunks = chunks
        self.k = k
        self.per_article = per_article
        self.model = model
        self._client = C.make_client()
        cache = (
            C.CACHE_DIR
            / f"emb_{model.replace('/', '_')}_{len(chunks)}_{C.CHUNK_SIZE}_{C.CHUNK_OVERLAP}.npz"
        )
        if cache.exists():
            arr = np.load(cache)["v"]
            if arr.shape[0] == len(chunks):
                self._v = arr
                return
        vecs = []
        batch = 128
        for s in range(0, len(chunks), batch):
            texts = [c.text[:6000] for c in chunks[s : s + batch]]
            resp = self._client.embeddings.create(model=model, input=texts)
            vecs.extend([d.embedding for d in resp.data])
            print(f"  embedding {min(s + batch, len(chunks))}/{len(chunks)}", end="\r")
        print()
        self._v = np.array(vecs, dtype="float32")
        np.savez_compressed(cache, v=self._v)

    def _scores(self, query: str):
        import numpy as np

        q = np.array(
            self._client.embeddings.create(model=self.model, input=[query]).data[0].embedding,
            dtype="float32",
        )
        return self._v @ q / (np.linalg.norm(self._v, axis=1) * np.linalg.norm(q) + 1e-9)


def get_retriever(kb: dict[str, dict] | None = None, kind: str = C.RETRIEVER, k: int = C.TOP_K):
    kb = kb or load_kb()
    ck = C.CACHE_DIR / f"chunks_{C.CHUNK_SIZE}_{C.CHUNK_OVERLAP}.pkl"
    if ck.exists():
        chunks = pickle.loads(ck.read_bytes())
    else:
        chunks = chunk_articles(kb)
        ck.write_bytes(pickle.dumps(chunks))
    print(f"[corpus] {len(kb)} 篇文章 → {len(chunks)} 个块（size={C.CHUNK_SIZE}, overlap={C.CHUNK_OVERLAP}）")
    return BM25Retriever(chunks, k) if kind == "bm25" else DenseRetriever(chunks, k)


def corpus_fingerprint(kb: dict[str, dict]) -> str:
    h = hashlib.sha1()
    for aid in sorted(kb):
        h.update(aid.encode())
        h.update(kb[aid]["contents"][:200].encode())
    return h.hexdigest()[:12]
