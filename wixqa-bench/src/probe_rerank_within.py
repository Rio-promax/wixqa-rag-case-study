"""篇内重排：先按向量定 15 篇，再在这 15 篇的所有块里 rerank 选锚点。

对比全局扩池重排（probe_rerank.py）：那个是 rerank 决定选哪 15 篇；
这个是篇已定，rerank 只决定每篇喂哪一块。

用法：
    python src/probe_rerank_within.py --limit-q 60
"""
from __future__ import annotations

import argparse
import json
import statistics as st
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

import probe_rerank as P

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache"
RAW = ROOT / "data" / "raw"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit-q", type=int, default=60)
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

    key = P.load_key()
    fed = allhit = anchor_ok = 0
    chars: list[int] = []
    lat: list[float] = []
    errs = 0
    for q in qs:
        at = P.qt(q["answer"])
        best, bs = None, -1
        for a in q["article_ids"]:
            for i in by_art.get(a, []):
                sc = len(at & P.qt(ca1[i]["body"])) / max(1, len(at))
                if sc > bs:
                    bs, best = sc, i

        qv = qvec[q["question"]]
        qv = qv / (np.linalg.norm(qv) or 1e-9)
        order = np.argsort(-(V @ qv), kind="stable").tolist()
        picked, seen = [], set()
        for i in order:
            a = ca1[i]["article_id"]
            if a in seen:
                continue
            seen.add(a)
            picked.append(i)
            if len(picked) >= args.k:
                break

        pool = [i for a in {ca1[p]["article_id"] for p in picked} for i in by_art[a]]
        docs = [ca1[i]["text"][:4000] for i in pool]
        t1 = time.time()
        try:
            ranked = P.rerank(q["question"], docs, key)
        except Exception as e:  # noqa: BLE001
            errs += 1
            print(f"  失败 {q['qid']}: {str(e)[:80]}", flush=True)
            continue
        lat.append(time.time() - t1)

        anchor: dict[str, int] = {}
        for j, _ in ranked:
            i = pool[j]
            anchor.setdefault(ca1[i]["article_id"], i)

        f: set[int] = set()
        for a, i in anchor.items():
            sibs = by_sec[ca1[i]["sec_id"]]
            p = sibs.index(i)
            for d in (p - 1, p, p + 1):
                if 0 <= d < len(sibs):
                    f.add(sibs[d])
        if best in f:
            fed += 1
        if best is not None and anchor.get(ca1[best]["article_id"]) == best:
            anchor_ok += 1
        if set(q["article_ids"]) <= set(anchor):
            allhit += 1
        chars.append(sum(len(ca1[i]["text"]) for i in f))

    n = len(qs) - errs
    print(
        f"n={n} 篇内 rerank：锚点命中答案块 {anchor_ok/n:.3f} | 答案块进窗口 {fed/n:.3f} | "
        f"全命中 {allhit/n:.3f} | 字符 {st.mean(chars):.0f} | rerank {st.mean(lat):.2f}s/题 | err {errs}"
    )
    out = ROOT / "runs" / "12_CA_offline" / "rerank_within.json"
    out.write_text(
        json.dumps(
            {"n": n, "anchor_ok": anchor_ok / n, "answer_fed": fed / n, "all_hit": allhit / n,
             "chars": st.mean(chars), "rerank_s": st.mean(lat), "errors": errs},
            ensure_ascii=False, indent=2,
        ),
        encoding="utf-8",
    )
    print(f"→ {out}")


if __name__ == "__main__":
    main()
