"""离线探针：把候选池扩大后加 bge-reranker-v2-m3，看答案块能否被拉进窗口。

对每个问题：
  1. 向量取 top-N 块（N=60/150/300）
  2. 用 BAAI/bge-reranker-v2-m3 对这 N 块重排
  3. 按重排顺序取前 15 篇（归一篇），每篇喂命中块 ±1（限同节）
  4. 统计：答案块在池内 / 答案块进窗口 / 全命中 / 字符

用法：
    python src/probe_rerank.py --limit-q 60
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics as st
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache"
RAW = ROOT / "data" / "raw"
ENV = ROOT.parent / ".env"
BASE = os.environ.get("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1")
MODEL = "BAAI/bge-reranker-v2-m3"
TOK = re.compile(r"[a-z0-9]+")
STOP = set(
    "the a an to how do i my me in of and on for is are can you your with what it this that be or at from "
    "when where which there their not no if by as we our us so than then them they he she his her".split()
)


def load_key() -> str:
    key = os.environ.get("SILICONFLOW_API_KEY")
    if key:
        return key
    for line in ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith("SILICONFLOW_API_KEY="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("缺少 SILICONFLOW_API_KEY")


def toks(t: str) -> list[str]:
    return TOK.findall((t or "").lower())


def qt(t: str) -> set[str]:
    return {x for x in toks(t) if x not in STOP and len(x) > 1}


def rerank(query: str, docs: list[str], key: str, retries: int = 5) -> list[tuple[int, float]]:
    body = json.dumps(
        {"model": MODEL, "query": query, "documents": docs, "top_n": len(docs), "return_documents": False}
    ).encode()
    req = urllib.request.Request(
        f"{BASE}/rerank", data=body, headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    )
    for a in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                data = json.loads(r.read())
            return [(d["index"], float(d.get("relevance_score", 0.0))) for d in data["results"]]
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


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit-q", type=int, default=60)
    ap.add_argument("--pools", default="60,150,300")
    ap.add_argument("--k", type=int, default=15)
    args = ap.parse_args()

    ca1 = [json.loads(l) for l in (CACHE / "chunks_ca1_250.jsonl").open(encoding="utf-8") if l.strip()]
    meta = json.loads((CACHE / "emb_ca1_250.meta.json").read_text(encoding="utf-8"))
    V = np.fromfile(CACHE / "emb_ca1_250.f32", dtype="float32").reshape(meta["n"], meta["dim"])
    V = V / np.maximum(np.linalg.norm(V, axis=1, keepdims=True), 1e-9)
    qvec = {}
    for l in (CACHE / "qvec_bge_m3.jsonl").open(encoding="utf-8"):
        r = json.loads(l)
        qvec[r["q"]] = np.asarray(r["v"], dtype="float32")
    qids = [json.loads(l)["qid"] for l in (ROOT / "runs" / "index" / "probe60.jsonl").open(encoding="utf-8")]
    rows = [json.loads(l) for l in (RAW / "wixqa_expertwritten.jsonl").open(encoding="utf-8")]
    allq = {f"expertwritten-{i:04d}": q for i, q in enumerate(rows)}
    qs = []
    for qid in qids[: args.limit_q]:
        q = dict(allq[qid])
        q["qid"] = qid
        qs.append(q)

    by_sec: dict[str, list[int]] = defaultdict(list)
    by_art: dict[str, list[int]] = defaultdict(list)
    for i, c in enumerate(ca1):
        by_sec[c["sec_id"]].append(i)
        by_art[c["article_id"]].append(i)
    for v in by_sec.values():
        v.sort(key=lambda i: ca1[i]["seq"])

    key = load_key()
    pools = [int(x) for x in args.pools.split(",")]
    out: dict = {}

    # 预计算每题的金标答案块（金标文章内与答案词重叠最高的块）
    best_blocks = {}
    for q in qs:
        at = qt(q["answer"])
        best, bs = None, -1
        for a in q["article_ids"]:
            for i in by_art.get(a, []):
                sc = len(at & qt(ca1[i]["body"])) / max(1, len(at))
                if sc > bs:
                    bs, best = sc, i
        best_blocks[q["qid"]] = best

    for N in pools:
        t0 = time.time()
        pool_has = fed = allhit = 0
        chars: list[int] = []
        lat: list[float] = []
        errs = 0
        for q in qs:
            qv = qvec[q["question"]]
            qv = qv / (np.linalg.norm(qv) or 1e-9)
            cand = np.argsort(-(V @ qv), kind="stable")[:N].tolist()
            docs = [ca1[i]["text"][:4000] for i in cand]
            t1 = time.time()
            try:
                order = rerank(q["question"], docs, key)
            except Exception as e:  # noqa: BLE001
                errs += 1
                print(f"  rerank 失败 N={N} {q['qid']}: {str(e)[:80]}", flush=True)
                continue
            lat.append(time.time() - t1)
            ranked = [cand[j] for j, _ in order]
            best = best_blocks[q["qid"]]
            if best in cand:
                pool_has += 1
            picked, seen = [], set()
            for i in ranked:
                a = ca1[i]["article_id"]
                if a in seen:
                    continue
                seen.add(a)
                picked.append(i)
                if len(picked) >= args.k:
                    break
            f: set[int] = set()
            for i in picked:
                sibs = by_sec[ca1[i]["sec_id"]]
                p = sibs.index(i)
                for d in (p - 1, p, p + 1):
                    if 0 <= d < len(sibs):
                        f.add(sibs[d])
            if best in f:
                fed += 1
            gold = set(q["article_ids"])
            if gold <= {ca1[i]["article_id"] for i in picked}:
                allhit += 1
            chars.append(sum(len(ca1[i]["text"]) for i in f))
        n = len(qs) - errs
        out[f"N{N}"] = {
            "n": n,
            "pool_has_answer": pool_has / max(1, n),
            "answer_fed": fed / max(1, n),
            "all_hit": allhit / max(1, n),
            "chars": float(np.mean(chars)) if chars else None,
            "rerank_s": float(np.mean(lat)) if lat else None,
            "errors": errs,
        }
        r = out[f"N{N}"]
        print(
            f"N={N:<4} 池内含答案块 {r['pool_has_answer']:.3f} | 答案块进窗口 {r['answer_fed']:.3f} | "
            f"全命中 {r['all_hit']:.3f} | 字符 {r['chars']:.0f} | rerank {r['rerank_s']:.2f}s/题 | err {errs}",
            flush=True,
        )
        print(f"  累计 {time.time()-t0:.0f}s", flush=True)

    p = ROOT / "runs" / "12_CA_offline" / "rerank_probe.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"→ {p}")


if __name__ == "__main__":
    main()
