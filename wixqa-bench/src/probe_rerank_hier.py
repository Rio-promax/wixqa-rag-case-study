"""Rerank 与父子框架的次序对照：先 rerank 再归并，还是先归并再 rerank。

召回固定为「向量 top-100 子块」（CA1，250 字块），只改排序与喂入的组合：

  V2  V-child10+win       不 rerank，top10 子块 → 同节 ±1          （CA1 k=10 对照）
  A1  R-child10+win       rerank 子块 → top10 子块 → 同节 ±1       （先 rerank 再展开）
  A2  R-child10-art10     rerank 子块 → 按篇去重 10 篇 → 锚点 ±1
  V1  V-sec10             不 rerank，父节取 max 子块向量分 → top10 节（对照）
  C1  R-child-pool-sec10  rerank 子块 → 父节取 max 子块分 → top10 节（两级）
  B1  R-sec10             子块归并到父节 → rerank 父节 → top10 节   （先归并再 rerank）
  B2  R-sec10-art10       父节 rerank → 按篇去重 → 10 篇的锚点节

阶段一：建 rerank 缓存（可断点续跑，一行一题）。阶段二：纯离线评估。

用法：
    python src/probe_rerank_hier.py --limit-q 200 --depth 100 --workers 3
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
from collections import defaultdict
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


def load_key() -> str:
    key = os.environ.get("SILICONFLOW_API_KEY")
    if key:
        return key
    for line in ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith("SILICONFLOW_API_KEY="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("缺少 SILICONFLOW_API_KEY")


def rerank(query: str, docs: list[str], key: str, retries: int = 5) -> list[float]:
    body = json.dumps(
        {"model": MODEL, "query": query, "documents": docs, "top_n": len(docs), "return_documents": False}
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
                time.sleep(min(20, 1.8 ** a))
                continue
            raise
        except Exception:
            if a < retries - 1:
                time.sleep(min(20, 1.8 ** a))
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


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit-q", type=int, default=200)
    ap.add_argument("--depth", type=int, default=100, help="向量召回的子块深度（=K）")
    ap.add_argument("--topn", type=int, default=10, help="rerank 后取前几个单位")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--budget", type=int, default=20000)
    ap.add_argument("--cache", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--skip-sec-rerank", action="store_true", help="不跑父节 rerank（省调用），只保留 4 组")
    args = ap.parse_args()
    if not args.cache:
        args.cache = f"runs/12_CA_offline/rerank_cache_d{args.depth}.jsonl"
    if not args.out:
        args.out = f"runs/12_CA_offline/rerank_hier_d{args.depth}.json"

    ca1 = [json.loads(l) for l in (CACHE / "chunks_ca1_250.jsonl").open(encoding="utf-8") if l.strip()]
    ca2 = [json.loads(l) for l in (CACHE / "chunks_ca2_section.jsonl").open(encoding="utf-8") if l.strip()]
    sec_text = {r["sec_id"]: r["text"] for r in ca2}
    V = np.fromfile(CACHE / "emb_ca1_250.f32", dtype="float32")
    meta = json.loads((CACHE / "emb_ca1_250.meta.json").read_text(encoding="utf-8"))
    V = V.reshape(meta["n"], meta["dim"])
    V = V / np.maximum(np.linalg.norm(V, axis=1, keepdims=True), 1e-9)

    qvec: dict[str, np.ndarray] = {}
    for l in (CACHE / "qvec_bge_m3.jsonl").open(encoding="utf-8"):
        r = json.loads(l)
        qvec[r["q"]] = np.asarray(r["v"], dtype="float32")

    qs = [json.loads(l) for l in (RAW / "wixqa_expertwritten.jsonl").open(encoding="utf-8") if l.strip()]
    qs = qs[: args.limit_q]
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

    print(f"CA1 {len(ca1)} 块 | CA2 {len(ca2)} 节 | 题 {len(qs)} | 召回深度 {args.depth}", flush=True)

    # 金标答案块：金标文章内与答案词重叠比例最高的块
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

    # ---------- 阶段一：建缓存 ----------
    cpath = ROOT / args.cache
    cpath.parent.mkdir(parents=True, exist_ok=True)
    done: dict[str, dict] = {}
    if cpath.exists():
        for l in cpath.open(encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                done[r["qid"]] = r
    todo = [q for q in qs if q["qid"] not in done]
    print(f"缓存已有 {len(done)} 题，待跑 {len(todo)} 题", flush=True)

    if todo:
        key = load_key()

        def work(q: dict) -> dict:
            qv = qvec[q["question"]]
            qv = qv / (np.linalg.norm(qv) or 1e-9)
            cand = np.argsort(-(V @ qv), kind="stable")[: args.depth].tolist()
            child_scores = rerank(q["question"], [ca1[i]["text"][:4000] for i in cand], key)

            order = sorted(range(len(cand)), key=lambda j: -child_scores[j])
            secs: list[str] = []
            seen: set[str] = set()
            for j in order:
                sid = ca1[cand[j]]["sec_id"]
                if sid in seen:
                    continue
                seen.add(sid)
                secs.append(sid)
                if len(secs) >= args.depth:
                    break
            if args.skip_sec_rerank:
                sec_scores = [0.0] * len(secs)
            else:
                sec_scores = rerank(q["question"], [sec_text[s][:4000] for s in secs], key)
            return {
                "qid": q["qid"],
                "cand": cand,
                "child_scores": child_scores,
                "secs": secs,
                "sec_scores": sec_scores,
            }

        t0 = time.time()
        n_done = 0
        with cpath.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(work, q): q for q in todo}
            for fu in as_completed(futs):
                q = futs[fu]
                try:
                    rec = fu.result()
                except Exception as e:  # noqa: BLE001
                    print(f"  失败 {q['qid']}: {str(e)[:100]}", flush=True)
                    continue
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
                done[rec["qid"]] = rec
                n_done += 1
                if n_done % 10 == 0:
                    print(f"  {n_done}/{len(todo)}  {time.time()-t0:.0f}s", flush=True)
        print(f"缓存完成 {time.time()-t0:.0f}s", flush=True)

    # ---------- 阶段二：离线评估 ----------
    def feed_chunks(idx_list: list[int]) -> tuple[list[int], set[int]]:
        return idx_list, set(idx_list)

    def feed_secs(sec_list: list[str]) -> tuple[list[str], set[int]]:
        cov: set[int] = set()
        for s in sec_list:
            cov.update(by_sec[s])
        return sec_list, cov

    configs = ["V2_child10_win", "A1_Rchild10_win", "A2_Rchild10_art10",
               "V1_sec10", "C1_Rchild_pool_sec10"]
    if not args.skip_sec_rerank:
        configs += ["B1_Rsec10", "B2_Rsec10_art10"]
    acc = {c: dict(all_hit=0, any_hit=0, ans_chunk=0, ans_sec=0,
                   units=[], chars=[], arts=[], vis=[], per_q={}) for c in configs}
    pool_has = 0

    for q in qs:
        rec = done.get(q["qid"])
        if rec is None:
            continue
        cand = rec["cand"]
        cs = np.asarray(rec["child_scores"], dtype="float32")
        secs = rec["secs"]
        ss = np.asarray(rec["sec_scores"], dtype="float32")
        best = oracle[q["qid"]]
        best_sec = ca1[best]["sec_id"] if best is not None else None
        pool_has += int(best is not None and best in cand)
        gold = set(q["article_ids"])
        T = args.topn

        # 父节 -> 其最大子块向量分 / 最大子块 rerank 分
        qv = qvec[q["question"]]
        qv = qv / (np.linalg.norm(qv) or 1e-9)
        vs = V[cand] @ qv
        sec_vmax: dict[str, float] = {}
        sec_rmax: dict[str, float] = {}
        for j, i in enumerate(cand):
            sid = ca1[i]["sec_id"]
            sec_vmax[sid] = max(sec_vmax.get(sid, -9e9), float(vs[j]))
            sec_rmax[sid] = max(sec_rmax.get(sid, -9e9), float(cs[j]))

        plans: dict[str, tuple[list[int], set[int], list[str]]] = {}

        order_v = np.argsort(-vs, kind="stable").tolist()
        top_v = [cand[j] for j in order_v[:T]]
        plans["V2_child10_win"] = (*feed_chunks(top_v), "chunk")
        order_r = np.argsort(-cs, kind="stable").tolist()
        top_r = [cand[j] for j in order_r[:T]]
        plans["A1_Rchild10_win"] = (*feed_chunks(top_r), "chunk")

        picked, seen = [], set()
        for j in order_r:
            a = ca1[cand[j]]["article_id"]
            if a in seen:
                continue
            seen.add(a)
            picked.append(cand[j])
            if len(picked) >= T:
                break
        plans["A2_Rchild10_art10"] = (*feed_chunks(picked), "chunk")

        sv = [s for s in sorted(sec_vmax, key=lambda x: -sec_vmax[x])[:T]]
        plans["V1_sec10"] = (*feed_secs(sv), "sec")
        sr = [s for s in sorted(sec_rmax, key=lambda x: -sec_rmax[x])[:T]]
        plans["C1_Rchild_pool_sec10"] = (*feed_secs(sr), "sec")
        b1 = [s for _, s in sorted(zip(rec["sec_scores"], secs), key=lambda x: -x[0])][:T]
        plans["B1_Rsec10"] = (*feed_secs(b1), "sec")
        picked_s, seen_a = [], set()
        for s in secs:
            a = sec_art[s]
            if a in seen_a:
                continue
            seen_a.add(a)
            picked_s.append(s)
            if len(picked_s) >= T:
                break
        plans["B2_Rsec10_art10"] = (*feed_secs(picked_s), "sec")

        for name, (items, cov, kind) in plans.items():
            if name not in acc:
                continue
            a = acc[name]
            if kind == "chunk":
                fed = items
                # 同节 ±1 展开
                expanded: list[int] = list(fed)
                for i in fed:
                    sibs = by_sec[ca1[i]["sec_id"]]
                    p = sibs.index(i)
                    for d in (p - 1, p, p + 1):
                        if 0 <= d < len(sibs) and sibs[d] not in expanded:
                            expanded.append(sibs[d])
                text = "\n".join(ca1[i]["text"] for i in expanded)
                cov = set(expanded)
                arts = {ca1[i]["article_id"] for i in fed}
                units = len(expanded)
            else:
                text = "\n".join(sec_text[s] for s in items)
                arts = {sec_art[s] for s in items}
                units = len(items)
            a["all_hit"] += gold <= arts
            a["any_hit"] += bool(gold & arts)
            a["ans_chunk"] += best is not None and best in cov
            a["ans_sec"] += best_sec is not None and best_sec in {ca1[i]["sec_id"] for i in cov}
            a["units"].append(units)
            a["chars"].append(len(text))
            a["arts"].append(len(arts))
            a["vis"].append(visible_ratio(q["answer"], text[: args.budget]))
            a["per_q"][q["qid"]] = {
                "all_hit": int(gold <= arts),
                "ans_chunk": int(best is not None and best in cov),
                "cov": sorted(cov),
            }

    n = sum(1 for q in qs if q["qid"] in done)
    print(f"有效题数 {n}/{len(qs)} | depth={args.depth} 池内含答案块 {pool_has/max(1,n):.3f}")
    results: dict[str, dict] = {}
    print(f"\n{'配置':22s} {'全命中':>7s} {'任中':>6s} {'答案块进':>8s} {'答案节进':>8s} {'单元':>5s} {'字符':>7s} {'可见率':>6s}")
    for name in configs:
        a = acc[name]
        vis = [x for x in a["vis"] if not math.isnan(x)]
        r = {
            "all_hit": a["all_hit"] / n,
            "any_hit": a["any_hit"] / n,
            "ans_chunk_fed": a["ans_chunk"] / n,
            "ans_sec_fed": a["ans_sec"] / n,
            "units": float(np.mean(a["units"])),
            "chars": float(np.mean(a["chars"])),
            "articles": float(np.mean(a["arts"])),
            "visible": float(np.mean(vis)) if vis else None,
            "detail": a["per_q"],
        }
        results[name] = r
        print(
            f"{name:22s} {r['all_hit']:7.3f} {r['any_hit']:6.3f} {r['ans_chunk_fed']:8.3f} "
            f"{r['ans_sec_fed']:8.3f} {r['units']:5.1f} {r['chars']:7.0f} {r['visible']:6.3f}",
            flush=True,
        )

    out = ROOT / args.out
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n→ {out}", flush=True)


if __name__ == "__main__":
    main()
