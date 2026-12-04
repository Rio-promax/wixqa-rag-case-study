"""把「混合池 → rerank → 父节」的离线结果固化成 15K 上下文文件，供 run_agent13 直接喂入。

链路：
  向量 top-100 ∪ BM25 top-100（去重）  →  rerank（分已在 hybrid_scores.jsonl）
  → 按「节内最高子块分」给节排序  →  按顺序累加整节，总量卡 15,000 字符，最多 14 节
  → 输出 {qid, contexts:[节文本]} 的 jsonl

用法：
    python src/build_ctx_hybrid.py --qids runs/index/probe60.jsonl --budget 15000 \
        --out runs/13_hybrid_sec15k/ctx.jsonl
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
from array import array
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache"
RAW = ROOT / "data" / "raw"
ENV = ROOT.parent / ".env"

TOK = re.compile(r"[a-z0-9]+")


def tokenize(t: str) -> list[str]:
    return TOK.findall((t or "").lower())


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.N = len(docs)
        self.post: dict[str, tuple[array, array]] = {}
        self.dl = np.zeros(self.N, dtype="float32")
        for i, d in enumerate(docs):
            tf = Counter(tokenize(d))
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
        for t in tokenize(q):
            ent = self.post.get(t)
            if ent is None:
                continue
            ids, tfs = ent
            idf = self.idf(t)
            for doc, f in zip(ids, tfs):
                s[doc] += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * self.dl[doc] / avg))
        return s


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--qids", default="runs/index/probe60.jsonl")
    ap.add_argument("--scores", default="runs/12_CA_offline/hybrid_scores.jsonl")
    ap.add_argument("--pool", type=int, default=100)
    ap.add_argument("--budget", type=int, default=15000)
    ap.add_argument("--max-sections", type=int, default=14)
    ap.add_argument("--out", default="runs/13_hybrid_sec15k/ctx.jsonl")
    ap.add_argument("--vec", default="data/cache/emb_ca1_250")
    ap.add_argument("--qvec", default="data/cache/qvec_bge_m3.jsonl")
    args = ap.parse_args()

    ca1 = [json.loads(l) for l in (CACHE / "chunks_ca1_250.jsonl").open(encoding="utf-8") if l.strip()]
    ca2 = [json.loads(l) for l in (CACHE / "chunks_ca2_section.jsonl").open(encoding="utf-8") if l.strip()]
    sec_text = {r["sec_id"]: r["text"] for r in ca2}
    sec_art = {c["sec_id"]: c["article_id"] for c in ca1}

    vp = Path(args.vec) if Path(args.vec).is_absolute() else (ROOT / args.vec)
    V = np.fromfile(str(vp) + ".f32", dtype="float32")
    meta = json.loads(Path(str(vp) + ".meta.json").read_text(encoding="utf-8"))
    V = V.reshape(meta["n"], meta["dim"])
    V = V / np.maximum(np.linalg.norm(V, axis=1, keepdims=True), 1e-9)

    qvec: dict[str, np.ndarray] = {}
    qp = Path(args.qvec) if Path(args.qvec).is_absolute() else (ROOT / args.qvec)
    for l in qp.open(encoding="utf-8"):
        r = json.loads(l)
        qvec[r["q"]] = np.asarray(r["v"], dtype="float32")

    rows = [json.loads(l) for l in (RAW / "wixqa_expertwritten.jsonl").open(encoding="utf-8") if l.strip()]
    allq = {f"expertwritten-{i:04d}": r for i, r in enumerate(rows)}
    qids = [json.loads(l)["qid"] for l in Path(ROOT / args.qids).read_text(encoding="utf-8").splitlines() if l.strip()]

    scores: dict[str, list[float]] = {}
    for l in (ROOT / args.scores).open(encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            scores[r["qid"]] = r["scores"]

    print(f"题 {len(qids)} | 有 rerank 分 {sum(1 for q in qids if q in scores)}", flush=True)
    bm = BM25([c["text"] for c in ca1])

    out_p = ROOT / args.out
    out_p.parent.mkdir(parents=True, exist_ok=True)
    stats = []
    with out_p.open("w", encoding="utf-8") as fh:
        for qid in qids:
            q = allq[qid]
            qv = qvec[q["question"]]
            qv = qv / (np.linalg.norm(qv) or 1e-9)
            vrank = np.argsort(-(V @ qv), kind="stable")[: args.pool].tolist()
            brank = np.argsort(-bm.scores(q["question"]), kind="stable")[: args.pool].tolist()
            union: list[int] = []
            seen: set[int] = set()
            for i in vrank + brank:
                if i in seen:
                    continue
                seen.add(i)
                union.append(i)
            sc = np.asarray(scores[qid], dtype="float32")
            assert len(sc) == len(union), f"{qid} 分数长度 {len(sc)} != 池 {len(union)}"

            sec_max: dict[str, float] = {}
            for j, i in enumerate(union):
                sid = ca1[i]["sec_id"]
                sec_max[sid] = max(sec_max.get(sid, -9e9), float(sc[j]))
            ordered = sorted(sec_max, key=lambda s: -sec_max[s])

            picked: list[str] = []
            total = 0
            for sid in ordered:
                t = sec_text[sid]
                if len(picked) >= args.max_sections:
                    break
                if total + len(t) > args.budget:
                    continue
                picked.append(sid)
                total += len(t) + 1

            ctxs = [sec_text[s] for s in picked]
            text = "\n".join(ctxs)
            stats.append((len(ctxs), len(text)))
            fh.write(json.dumps({"qid": qid, "contexts": ctxs, "chars": len(text), "n_sections": len(ctxs),
                                 "items": [{"article_id": sec_art[s], "text": sec_text[s]} for s in picked]},
                                ensure_ascii=False) + "\n")

    n = len(stats)
    print(f"→ {out_p}")
    print(f"平均节数 {sum(s[0] for s in stats)/n:.1f} | 平均字符 {sum(s[1] for s in stats)/n:.0f} "
          f"| 最大 {max(s[1] for s in stats)} | 超 15K 的题 {sum(1 for s in stats if s[1] > args.budget)}")


if __name__ == "__main__":
    main()
