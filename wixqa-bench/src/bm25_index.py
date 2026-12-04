"""整篇 BM25 索引：可持久化、可复用。

形态（15_paper3 实测最优的纯词法臂）：
- 文档单位：整篇文章（`data/raw/wix_kb_corpus.jsonl` 的 contents）
- 分词：标识符切分（驼峰 / `_ - . /` / 版本号），保留原词
- 参数：k1=1.5, b=0.75, BM25Okapi 形式
- 200 题实测：全命中 0.535（块级是 0.510，节级 0.485）

用法：
    python src/bm25_index.py --build
    python src/bm25_index.py --eval
    python src/bm25_index.py --query "prevent double booking"
"""
from __future__ import annotations

import argparse
import json
import math
import pickle
import re
import time
from array import array
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache"
RAW = ROOT / "data" / "raw"
PREFIX = CACHE / "bm25_article_split"

WORD = re.compile(r"[A-Za-z0-9]+(?:[._\-/][A-Za-z0-9]+)*")
CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")


def tokenize_split(t: str) -> list[str]:
    """标识符切分：WixBookings → wix/bookings/wixbookings；sub-domain → sub/domain/sub-domain/subdomain；2.0 保留整体。"""
    out: list[str] = []
    for m in WORD.finditer(t):
        raw = m.group()
        parts = [p for p in re.split(r"[._\-/]", raw) if p]
        for p in parts:
            subs = CAMEL.findall(p)
            if len(subs) > 1:
                out.extend(s.lower() for s in subs)
                out.append(p.lower())
            else:
                out.append(p.lower())
        if len(parts) > 1:
            out.append(raw.lower())
    return [x for x in out if not (len(x) == 1 and x.isdigit())]


class ArticleBM25:
    name = "bm25_article_split"

    def __init__(self, ids: list[str], texts: list[str], k1: float = 1.5, b: float = 0.75):
        self.ids = ids
        self.k1, self.b = k1, b
        self.N = len(texts)
        self.post: dict[str, tuple[array, array]] = {}
        self.dl = np.zeros(self.N, dtype="float32")
        for i, d in enumerate(texts):
            tf = Counter(tokenize_split(d))
            self.dl[i] = sum(tf.values())
            for t, f in tf.items():
                ent = self.post.get(t)
                if ent is None:
                    ent = (array("i"), array("i"))
                    self.post[t] = ent
                ent[0].append(i)
                ent[1].append(f)
        self.avgdl = float(self.dl.mean()) or 1.0
        self._idf: dict[str, float] = {}

    def idf(self, t: str) -> float:
        v = self._idf.get(t)
        if v is None:
            n = len(self.post[t][0])
            v = math.log((self.N - n + 0.5) / (n + 0.5) + 1)
            self._idf[t] = v
        return v

    def scores(self, q: str) -> np.ndarray:
        s = np.zeros(self.N, dtype="float32")
        k1, b, avg = self.k1, self.b, self.avgdl
        for t in tokenize_split(q):
            ent = self.post.get(t)
            if ent is None:
                continue
            ids, tfs = ent
            idf = self.idf(t)
            for doc, f in zip(ids, tfs):
                s[doc] += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * self.dl[doc] / avg))
        return s

    def top_articles(self, q: str, k: int = 10) -> list[str]:
        s = self.scores(q)
        return [self.ids[int(i)] for i in np.argsort(-s)[:k]]

    def save(self, prefix: Path = PREFIX) -> None:
        prefix.parent.mkdir(parents=True, exist_ok=True)
        with prefix.with_suffix(".pkl").open("wb") as f:
            pickle.dump(self, f, protocol=4)
        meta = {
            "name": self.name,
            "n": self.N,
            "vocab": len(self.post),
            "k1": self.k1,
            "b": self.b,
            "avgdl": round(self.avgdl, 1),
            "tokenizer": "identifier_split",
            "unit": "whole_article",
            "source": "data/raw/wix_kb_corpus.jsonl",
            "built_at": time.strftime("%Y-%m-%d %H:%M"),
            "note": "RRF 权重不前置于索引；权重是 dev 集上的可调参数，索引本身不绑定融合策略。",
        }
        prefix.with_suffix(".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, prefix: Path = PREFIX) -> "ArticleBM25":
        with prefix.with_suffix(".pkl").open("rb") as f:
            return pickle.load(f)


def load_kb() -> tuple[list[str], list[str]]:
    rows = [json.loads(l) for l in (RAW / "wix_kb_corpus.jsonl").open(encoding="utf-8") if l.strip()]
    kb = {str(r["id"]): (r.get("contents") or "").strip() for r in rows}
    ids = sorted(kb)
    return ids, [kb[a] for a in ids]


def build() -> None:
    ids, texts = load_kb()
    t0 = time.time()
    idx = ArticleBM25(ids, texts)
    idx.save()
    print(f"建好 {idx.N} 篇 | 词表 {len(idx.post)} | avgdl {idx.avgdl:.0f} | {time.time()-t0:.0f}s")
    print(f"→ {PREFIX}.pkl / .meta.json")


def evaluate() -> None:
    qs = [json.loads(l) for l in (RAW / "wixqa_expertwritten.jsonl").open(encoding="utf-8") if l.strip()]
    idx = ArticleBM25.load()
    hit = any_hit = 0
    t0 = time.time()
    for q in qs:
        got = set(idx.top_articles(q["question"], 10))
        gold = set(q["article_ids"])
        hit += gold <= got
        any_hit += bool(gold & got)
    print(f"200 题 | 全命中 {hit/len(qs):.3f} | 任中 {any_hit/len(qs):.3f} | {time.time()-t0:.0f}s")


def query(q: str, k: int = 5) -> None:
    idx = ArticleBM25.load()
    for a in idx.top_articles(q, k):
        print(a)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--eval", action="store_true")
    ap.add_argument("--query", default="")
    args = ap.parse_args()
    if args.build:
        build()
    if args.eval:
        evaluate()
    if args.query:
        query(args.query)


if __name__ == "__main__":
    main()
