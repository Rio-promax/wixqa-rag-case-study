"""CA1 / CA2 离线检索对比：vector、BM25、RRF 三种召回。

两套共用同一套 250 字块向量与 BM25 索引，只改「喂什么」：
CA1：按篇去重取 k=10 篇，每篇喂命中块 ±1（限同一 h2 节），块带 [篇名 > 节名]。
CA2：取 top-k 命中块，映射到所属 h2 整节，节去重后喂整节；不做篇级归一化。

用法：
    python src/eval_ca_offline.py --limit-q 200
"""
from __future__ import annotations

import argparse
import json
import math
import re
import time
from array import array
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache"
RAW = ROOT / "data" / "raw"

TOK = re.compile(r"[a-z0-9]+")
STOP = set(
    "the a an to how do i my me in of and on for is are can you your with what it this that be or at from "
    "when where which there their not no if by as we our us so than then them they he she his her".split()
)


def tokenize(t: str) -> list[str]:
    return TOK.findall(t.lower())


def qtokens(t: str) -> set[str]:
    return {x for x in tokenize(t) if x not in STOP and len(x) > 1}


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


def load_vec(prefix: Path) -> np.ndarray:
    meta = json.loads(prefix.with_suffix(".meta.json").read_text(encoding="utf-8"))
    v = np.fromfile(prefix.with_suffix(".f32"), dtype="float32").reshape(meta["n"], meta["dim"])
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


def rrf(vec_rank: np.ndarray, bm_rank: np.ndarray, depth: int, k: int = 60, wv: float = 1.0, wb: float = 1.0) -> list[int]:
    score: dict[int, float] = {}
    for r, d in enumerate(vec_rank[:depth].tolist()):
        score[d] = score.get(d, 0.0) + wv / (k + r + 1)
    for r, d in enumerate(bm_rank[:depth].tolist()):
        score[d] = score.get(d, 0.0) + wb / (k + r + 1)
    return sorted(score, key=lambda d: -score[d])


def visible_ratio(answer: str, ctx: str) -> float:
    sents = [s for s in re.split(r"(?<=[.!?])\s+", answer or "") if len(s) > 20]
    if not sents:
        return float("nan")
    ctx_t = set(tokenize(ctx))
    hit = sum(1 for s in sents if len(qtokens(s) & ctx_t) / max(1, len(qtokens(s))) >= 0.5)
    return hit / len(sents)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit-q", type=int, default=200)
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--depth", type=int, default=200)
    ap.add_argument("--rrf-k", type=int, default=60)
    ap.add_argument("--budget", type=int, default=20000)
    ap.add_argument("--out", default="runs/12_CA_offline/results.json")
    args = ap.parse_args()

    ca1 = [json.loads(l) for l in (CACHE / "chunks_ca1_250.jsonl").open(encoding="utf-8") if l.strip()]
    ca2 = [json.loads(l) for l in (CACHE / "chunks_ca2_section.jsonl").open(encoding="utf-8") if l.strip()]
    sec_text = {r["sec_id"]: r["text"] for r in ca2}
    sec_body_len = {r["sec_id"]: len(r["text"]) for r in ca2}
    V = load_vec(CACHE / "emb_ca1_250")
    qs = [json.loads(l) for l in (RAW / "wixqa_expertwritten.jsonl").open(encoding="utf-8") if l.strip()][: args.limit_q]
    qvec = {}
    for l in (CACHE / "qvec_bge_m3.jsonl").open(encoding="utf-8"):
        r = json.loads(l)
        qvec[r["q"]] = np.asarray(r["v"], dtype="float32")
    if any(q["question"] not in qvec for q in qs):
        raise SystemExit("query 向量缺失")

    print(f"CA1 {len(ca1)} 块 | CA2 {len(ca2)} 节 | 题 {len(qs)} | k={args.k}", flush=True)
    t0 = time.time()
    bm = BM25([c["text"] for c in ca1])
    print(f"BM25 建好 {time.time()-t0:.0f}s | 词表 {len(bm.post)}", flush=True)

    by_sec: dict[str, list[int]] = defaultdict(list)
    for i, c in enumerate(ca1):
        by_sec[c["sec_id"]].append(i)
    for v in by_sec.values():
        v.sort(key=lambda i: ca1[i]["seq"])

    results: dict[str, dict] = {}
    schemes = ("ca1", "ca1n", "ca2", "ca2n")
    acc = {f"{s}/{m}": dict(all_hit=0, any_hit=0, units=[], chars=[], arts=[], vis=[])
           for s in schemes for m in ("vector", "bm25", "rrf", "rrf3")}
    for mode in ("vector", "bm25", "rrf", "rrf3"):
        for q in qs:
            qv = qvec[q["question"]]
            qv = qv / (np.linalg.norm(qv) or 1e-9)
            if mode == "vector":
                rank = np.argsort(-(V @ qv), kind="stable")
            elif mode == "bm25":
                rank = np.argsort(-(bm.scores(q["question"])), kind="stable")
            else:
                vr = np.argsort(-(V @ qv), kind="stable")
                br = np.argsort(-(bm.scores(q["question"])), kind="stable")
                rank = np.asarray(rrf(vr, br, args.depth, args.rrf_k, 3.0 if mode == "rrf3" else 1.0, 1.0), dtype="int64")

            for scheme in schemes:
                feed: list[str] = []
                if scheme in ("ca1", "ca1n"):
                    picked, seen = [], set()
                    for i in rank.tolist():
                        unit = ca1[i]["article_id"] if scheme == "ca1" else i
                        if unit in seen:
                            continue
                        seen.add(unit)
                        picked.append(i)
                        if len(picked) >= args.k:
                            break
                    fed_idx: list[int] = []
                    for i in picked:
                        sibs = by_sec[ca1[i]["sec_id"]]
                        p = sibs.index(i)
                        for d in (p - 1, p, p + 1):
                            if 0 <= d < len(sibs) and sibs[d] not in fed_idx:
                                fed_idx.append(sibs[d])
                    feed = [ca1[i]["text"] for i in fed_idx]
                    selected_arts = {ca1[i]["article_id"] for i in picked}
                else:
                    picked, seen = [], set()
                    for i in rank.tolist():
                        if scheme == "ca2":
                            unit = ca1[i]["sec_id"]
                        else:  # ca2n：先按篇去重，再取该篇锚点所属的节
                            unit = ca1[i]["article_id"]
                        if unit in seen:
                            continue
                        seen.add(unit)
                        picked.append(i)
                        if len(picked) >= args.k:
                            break
                    secs, seen_sec = [], set()
                    for i in picked:
                        sid = ca1[i]["sec_id"]
                        if sid in seen_sec:
                            continue
                        seen_sec.add(sid)
                        secs.append(sid)
                    feed = [sec_text[s] for s in secs]
                    selected_arts = {ca1[i]["article_id"] for i in picked}

                text = "\n".join(feed)
                gold = set(q["article_ids"])
                key = f"{scheme}/{mode}"
                a = acc[key]
                a["all_hit"] += gold <= selected_arts
                a["any_hit"] += bool(gold & selected_arts)
                a["units"].append(len(feed))
                a["chars"].append(len(text))
                a["arts"].append(len(selected_arts))
                a["vis"].append(visible_ratio(q["answer"], text[: args.budget]))

    for key, a in acc.items():
        m = len(qs)
        vis_ok = [x for x in a["vis"] if not math.isnan(x)]
        results[key] = {
            "all_hit": a["all_hit"] / m,
            "any_hit": a["any_hit"] / m,
            "units": float(np.mean(a["units"])),
            "chars": float(np.mean(a["chars"])),
            "articles": float(np.mean(a["arts"])),
            "visible": float(np.mean(vis_ok)) if vis_ok else None,
            "n_q": m,
        }
        r = results[key]
        print(
            f"{key:14s} 全命中 {r['all_hit']:.3f} | 任中 {r['any_hit']:.3f} | "
            f"单元 {r['units']:.1f} | 文章 {r['articles']:.1f} | 字符 {r['chars']:.0f} | "
            f"可见率 {r['visible']:.3f}",
            flush=True,
        )

    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n→ {out} | 总耗时 {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
