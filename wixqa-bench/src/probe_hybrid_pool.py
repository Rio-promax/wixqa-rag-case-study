"""混合池探针：向量 ∪ BM25 当候选池，再由 rerank 定排序。

背景：深池（100→300）只让池覆盖从 0.680 涨到 0.810，但答案块进上下文只 +2 点，
因为答案块落在 101–300 名时转换率只有 31%。混合池的假设是另一条路：
BM25 可能把答案块直接排进前 10 名（转换率 97%），而不是塞到池子深处。

四组配置（池固定 = 向量 top-100 ∪ BM25 top-100，去重）：
  H_chunk10_win          池 → rerank → top10 块 → 同节 ±1
  H_sec10                池 → rerank → 父节取 max 子块分 → top10 节
  H_chunk10_win_norank   池 → 按向量分 top10 块 → ±1（对照）
  H_sec10_norank         池 → 父节取 max 向量分 → top10 节（对照）

同时输出诊断：答案块在向量/BM25/融合池/rerank 后各自的名次。

用法：
    python src/probe_hybrid_pool.py --limit-q 200 --pool 100 --workers 3
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import time
import urllib.error
import urllib.request
from array import array
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache"
RAW = ROOT / "data" / "raw"
OUTDIR = ROOT / "runs" / "12_CA_offline"
ENV = ROOT.parent / ".env"
BASE = os.environ.get("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1")
MODEL = "BAAI/bge-reranker-v2-m3"

TOK = re.compile(r"[a-z0-9]+")
STOP = set(
    "the a an to how do i my me in of and on for is are can you your with what it this that be or at from "
    "when where which there their not no if by as we our us so than then them they he she his her".split()
)


def tokenize(t: str) -> list[str]:
    return TOK.findall((t or "").lower())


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


def load_key() -> str:
    key = os.environ.get("SILICONFLOW_API_KEY")
    if key:
        return key
    for line in ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith("SILICONFLOW_API_KEY="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("缺少 SILICONFLOW_API_KEY")


def rerank(query: str, docs: list[str], key: str, model: str = MODEL, retries: int = 6) -> list[float]:
    body = json.dumps(
        {"model": model, "query": query, "documents": docs, "top_n": len(docs), "return_documents": False}
    ).encode()
    req = urllib.request.Request(
        f"{BASE}/rerank", data=body, headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    )
    for a in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=240) as r:
                data = json.loads(r.read())
            out = [0.0] * len(docs)
            for d in data["results"]:
                out[d["index"]] = float(d.get("relevance_score", 0.0))
            return out
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and a < retries - 1:
                time.sleep(min(30, 1.8 ** a))
                continue
            raise
        except Exception:
            if a < retries - 1:
                time.sleep(min(30, 1.8 ** a))
                continue
            raise
    raise RuntimeError("rerank 重试耗尽")


def visible_ratio(answer: str, ctx: str) -> float:
    sents = [s for s in re.split(r"(?<=[.!?])\s+", answer or "") if len(s) > 20]
    if not sents:
        return float("nan")
    ctx_t = set(tokenize(ctx))
    hit = sum(1 for s in sents if len(qtokens(s) & ctx_t) / max(1, len(qtokens(s))) >= 0.5)
    return hit / len(sents)


def pct(xs: list[int], p: float) -> int:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(len(xs) * p))] if xs else -1


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit-q", type=int, default=200)
    ap.add_argument("--pool", type=int, default=100, help="向量取 top-N，BM25 也取 top-N")
    ap.add_argument("--topn", type=int, default=10)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--cache", default="runs/12_CA_offline/hybrid_scores.jsonl")
    ap.add_argument("--out", default="runs/12_CA_offline/hybrid_pool.json")
    ap.add_argument("--vec", default="data/cache/emb_ca1_250", help="块向量前缀")
    ap.add_argument("--qvec", default="data/cache/qvec_bge_m3.jsonl", help="查询向量文件")
    ap.add_argument("--rerank-model", default=MODEL)
    ap.add_argument("--chunks", default="data/cache/chunks_ca1_250.jsonl")
    ap.add_argument("--text-field", default="text",
                    help="BM25/喂入读哪个字段。doc2query 时传 text_orig，"
                         "否则问句会进上下文")
    ap.add_argument("--rerank-field", default="",
                    help="rerank 读哪个字段。空=跟 text-field；传 text 可探测"
                         "\"reranker 看到问句\"的上限，但注意 query-query 相似有高估风险")
    args = ap.parse_args()
    rrf_field = args.rerank_field or args.text_field

    def tfield(c: dict, f: str) -> str:
        return c.get(f) or c["text"]

    cpath = Path(args.chunks) if Path(args.chunks).is_absolute() else (ROOT / args.chunks)
    ca1 = [json.loads(l) for l in cpath.open(encoding="utf-8") if l.strip()]
    sec_text = {r["sec_id"]: r["text"] for r in
                (json.loads(l) for l in (CACHE / "chunks_ca2_section.jsonl").open(encoding="utf-8") if l.strip())}
    vprefix = Path(args.vec) if Path(args.vec).is_absolute() else (ROOT / args.vec)
    V = np.fromfile(str(vprefix) + ".f32", dtype="float32")
    meta = json.loads(Path(str(vprefix) + ".meta.json").read_text(encoding="utf-8"))
    V = V.reshape(meta["n"], meta["dim"])
    V = V / np.maximum(np.linalg.norm(V, axis=1, keepdims=True), 1e-9)

    qvec: dict[str, np.ndarray] = {}
    qpath = Path(args.qvec) if Path(args.qvec).is_absolute() else (ROOT / args.qvec)
    for l in qpath.open(encoding="utf-8"):
        r = json.loads(l)
        qvec[r["q"]] = np.asarray(r["v"], dtype="float32")

    qs = [json.loads(l) for l in (RAW / "wixqa_expertwritten.jsonl").open(encoding="utf-8") if l.strip()][: args.limit_q]
    for i, q in enumerate(qs):
        q["qid"] = f"expertwritten-{i:04d}"

    by_sec: dict[str, list[int]] = defaultdict(list)
    by_art: dict[str, list[int]] = defaultdict(list)
    for i, c in enumerate(ca1):
        by_sec[c["sec_id"]].append(i)
        by_art[c["article_id"]].append(i)
    for v in by_sec.values():
        v.sort(key=lambda i: ca1[i]["seq"])
    sec_art = {c["sec_id"]: c["article_id"] for c in ca1}

    print(f"CA1 {len(ca1)} 块 | 题 {len(qs)} | 池 = 向量 top-{args.pool} ∪ BM25 top-{args.pool}", flush=True)
    t0 = time.time()
    bm = BM25([tfield(c, args.text_field) for c in ca1])
    print(f"BM25 建好 {time.time()-t0:.0f}s | 词表 {len(bm.post)}", flush=True)

    oracle: dict[str, int | None] = {}
    for q in qs:
        at = qtokens(q["answer"])
        best, bs = None, -1.0
        for a in q["article_ids"]:
            for i in by_art.get(a, []):
                sc = len(at & qtokens(ca1[i]["body"])) / max(1, len(at))
                if sc > bs:
                    bs, best = sc, i
        oracle[q["qid"]] = best

    # ---------- 阶段一：建池（CPU，单线程） ----------
    pools: dict[str, dict] = {}
    t1 = time.time()
    for q in qs:
        qv = qvec[q["question"]]
        qv = qv / (np.linalg.norm(qv) or 1e-9)
        vs = V @ qv
        vrank = np.argsort(-vs, kind="stable")[: args.pool].tolist()
        brank = np.argsort(-bm.scores(q["question"]), kind="stable")[: args.pool].tolist()
        union: list[int] = []
        seen: set[int] = set()
        for i in vrank + brank:
            if i in seen:
                continue
            seen.add(i)
            union.append(i)
        pools[q["qid"]] = {"union": union, "vrank": vrank, "brank": brank}
    print(f"池建好 {time.time()-t1:.0f}s | 平均池大小 {np.mean([len(p['union']) for p in pools.values()]):.0f}", flush=True)

    # ---------- 阶段二：rerank（网络，多线程） ----------
    cpath = ROOT / args.cache
    cpath.parent.mkdir(parents=True, exist_ok=True)
    done: dict[str, list[float]] = {}
    if cpath.exists():
        for l in cpath.open(encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                done[r["qid"]] = r["scores"]
    todo = [q for q in qs if q["qid"] not in done]
    print(f"rerank 缓存 {len(done)} 题，待跑 {len(todo)} 题", flush=True)

    if todo:
        key = load_key()

        def work(q: dict) -> dict:
            un = pools[q["qid"]]["union"]
            return {"qid": q["qid"], "scores": rerank(q["question"], [tfield(ca1[i], rrf_field)[:4000] for i in un], key, args.rerank_model)}

        t2 = time.time()
        n = 0
        fails: list[str] = []
        with cpath.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(work, q): q for q in todo}
            for fu in as_completed(futs):
                q = futs[fu]
                try:
                    rec = fu.result()
                except Exception as e:  # noqa: BLE001
                    fails.append(q["qid"])
                    print(f"  失败 {q['qid']}: {str(e)[:90]}", flush=True)
                    continue
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
                done[rec["qid"]] = rec["scores"]
                n += 1
                if n % 20 == 0:
                    print(f"  {n}/{len(todo)} {time.time()-t2:.0f}s", flush=True)
        print(f"rerank 完成 {time.time()-t2:.0f}s | 失败 {len(fails)}", flush=True)

    # ---------- 阶段三：评估 ----------
    configs = ["H_chunk10_win_norank", "H_chunk10_win", "H_sec10_norank", "H_sec10"]
    acc = {c: dict(all_hit=0, any_hit=0, ans_chunk=0, units=[], chars=[], arts=[], vis=[], per_q={})
           for c in configs}
    diag = dict(n=0, in_v=0, in_b=0, in_u=0, v10=0, b10=0, r10=0, r30=0,
                vr=[], br=[], rr=[])
    T = args.topn

    for q in qs:
        rec_p = pools[q["qid"]]
        un = rec_p["union"]
        if q["qid"] not in done:
            continue
        sc = np.asarray(done[q["qid"]], dtype="float32")
        qv = qvec[q["question"]]
        qv = qv / (np.linalg.norm(qv) or 1e-9)
        vs = V[un] @ qv
        best = oracle[q["qid"]]
        gold = set(q["article_ids"])

        # 诊断
        diag["n"] += 1
        if best is not None:
            if best in rec_p["vrank"]:
                diag["in_v"] += 1
                diag["vr"].append(rec_p["vrank"].index(best))
                if rec_p["vrank"].index(best) < 10:
                    diag["v10"] += 1
            if best in rec_p["brank"]:
                diag["in_b"] += 1
                diag["br"].append(rec_p["brank"].index(best))
                if rec_p["brank"].index(best) < 10:
                    diag["b10"] += 1
            if best in un:
                diag["in_u"] += 1
                r = int(np.where(np.asarray(un) == best)[0][0])
                diag["rr"].append(r)
        order_r = np.argsort(-sc, kind="stable").tolist()
        if best is not None:
            pos = next((k for k, j in enumerate(order_r) if un[j] == best), None)
            if pos is not None:
                if pos < 10:
                    diag["r10"] += 1
                if pos < 30:
                    diag["r30"] += 1
        order_v = np.argsort(-vs, kind="stable").tolist()

        sec_rmax: dict[str, float] = {}
        sec_vmax: dict[str, float] = {}
        for j, i in enumerate(un):
            sid = ca1[i]["sec_id"]
            sec_rmax[sid] = max(sec_rmax.get(sid, -9e9), float(sc[j]))
            sec_vmax[sid] = max(sec_vmax.get(sid, -9e9), float(vs[j]))

        plans: dict[str, tuple[list[int] | list[str], str]] = {}
        plans["H_chunk10_win_norank"] = ([un[j] for j in order_v[:T]], "chunk")
        plans["H_chunk10_win"] = ([un[j] for j in order_r[:T]], "chunk")
        plans["H_sec10_norank"] = (sorted(sec_vmax, key=lambda x: -sec_vmax[x])[:T], "sec")
        plans["H_sec10"] = (sorted(sec_rmax, key=lambda x: -sec_rmax[x])[:T], "sec")

        for name, (items, kind) in plans.items():
            a = acc[name]
            if kind == "chunk":
                expanded: list[int] = list(items)
                for i in items:
                    sibs = by_sec[ca1[i]["sec_id"]]
                    p = sibs.index(i)
                    for d in (p - 1, p, p + 1):
                        if 0 <= d < len(sibs) and sibs[d] not in expanded:
                            expanded.append(sibs[d])
                text = "\n".join(tfield(ca1[i], args.text_field) for i in expanded)
                cov = set(expanded)
                arts = {ca1[i]["article_id"] for i in items}
                units = len(expanded)
            else:
                text = "\n".join(sec_text[s] for s in items)
                cov = set()
                for s in items:
                    cov.update(by_sec[s])
                arts = {sec_art[s] for s in items}
                units = len(items)
            a["all_hit"] += gold <= arts
            a["any_hit"] += bool(gold & arts)
            a["ans_chunk"] += best is not None and best in cov
            a["units"].append(units)
            a["chars"].append(len(text))
            a["arts"].append(len(arts))
            a["vis"].append(visible_ratio(q["answer"], text))
            a["per_q"][q["qid"]] = {"all_hit": int(gold <= arts), "ans_chunk": int(best is not None and best in cov)}

    n = diag["n"]
    print(f"\n有效题数 {n}")
    print(f"池覆盖：向量 {diag['in_v']/n:.3f} | BM25 {diag['in_b']/n:.3f} | 并集 {diag['in_u']/n:.3f}")
    print(f"答案块名次 <10：向量 {diag['v10']/n:.3f} | BM25 {diag['b10']/n:.3f} | 池内 rerank 后 {diag['r10']/n:.3f}")
    print(f"rerank 后 <30：{diag['r30']/n:.3f}")
    if diag["vr"]:
        print(f"名次分位 p50：向量 {pct(diag['vr'],.5)} | BM25 {pct(diag['br'],.5)} | 池内原始位 {pct(diag['rr'],.5)}")

    results: dict[str, dict] = {}
    print(f"\n{'配置':24s} {'全命中':>7s} {'任中':>6s} {'答案块进':>8s} {'单元':>5s} {'字符':>7s} {'可见率':>6s}")
    for name in configs:
        a = acc[name]
        vis = [x for x in a["vis"] if not math.isnan(x)]
        r = {
            "all_hit": a["all_hit"] / n,
            "any_hit": a["any_hit"] / n,
            "ans_chunk_fed": a["ans_chunk"] / n,
            "units": float(np.mean(a["units"])),
            "chars": float(np.mean(a["chars"])),
            "articles": float(np.mean(a["arts"])),
            "visible": float(np.mean(vis)) if vis else None,
            "detail": a["per_q"],
        }
        results[name] = r
        print(f"{name:24s} {r['all_hit']:7.3f} {r['any_hit']:6.3f} {r['ans_chunk_fed']:8.3f} "
              f"{r['units']:5.1f} {r['chars']:7.0f} {r['visible']:6.3f}", flush=True)

    results["_diag"] = {k: (v if not isinstance(v, list) else len(v)) for k, v in diag.items()}
    out = ROOT / args.out
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n→ {out}", flush=True)


if __name__ == "__main__":
    main()
