"""A 线离线评估：句子级索引（第 1 步）与双粒度并集（第 2 步）。

mode=sent：
  问句 → 句子向量 top-N → 每个节取「节内最高句分」 → 按分排序，累加整节至 15K
mode=dual：
  句子 top-50 映射回块 ∪ 块向量 top-50 → rerank 这批块 → 每个节取「节内最高块分」 → 累加整节至 15K

指标：
  hit_sent10 / hit_sent30  答案句是否进句级 top-10 / top-30（诊断用，与块级指标不同尺）
  sec_fed                  答案句所属的节是否被喂入
  chunk_fed                答案块是否被喂入
  all_hit                  金标文章是否全被选中
  chars / units            实际喂入

用法：
  python src/eval_sent_offline.py --mode sent --topn 100
  python src/eval_sent_offline.py --mode dual --topn 50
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
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache"
RAW = ROOT / "data" / "raw"
ENV = ROOT.parent / ".env"
BASE = os.environ.get("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1")
RERANK_MODEL = "BAAI/bge-reranker-v2-m3"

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
    body = json.dumps({"model": RERANK_MODEL, "query": query, "documents": docs,
                       "top_n": len(docs), "return_documents": False}).encode()
    req = urllib.request.Request(f"{BASE}/rerank", data=body,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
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
    ap.add_argument("--mode", choices=["sent", "dual"], default="sent")
    ap.add_argument("--topn", type=int, default=100, help="句级候选深度（dual 模式为每边 50）")
    ap.add_argument("--limit-q", type=int, default=200)
    ap.add_argument("--budget", type=int, default=15000)
    ap.add_argument("--max-sections", type=int, default=14)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    if not args.out:
        args.out = f"runs/14_A_line/step{'1_sentence' if args.mode == 'sent' else '2_dual'}/eval.json"

    sent = [json.loads(l) for l in (CACHE / "sent_ca1.jsonl").open(encoding="utf-8") if l.strip()]
    ca1 = [json.loads(l) for l in (CACHE / "chunks_ca1_250.jsonl").open(encoding="utf-8") if l.strip()]
    ca2 = [json.loads(l) for l in (CACHE / "chunks_ca2_section.jsonl").open(encoding="utf-8") if l.strip()]
    sec_text = {r["sec_id"]: r["text"] for r in ca2}
    sec_art = {c["sec_id"]: c["article_id"] for c in ca1}

    def load_vec(prefix: Path) -> np.ndarray:
        meta = json.loads(prefix.with_suffix(".meta.json").read_text(encoding="utf-8"))
        v = np.fromfile(prefix.with_suffix(".f32"), dtype="float32").reshape(meta["n"], meta["dim"])
        return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)

    VS = load_vec(CACHE / "emb_sent_ca1")
    VC = load_vec(CACHE / "emb_ca1_250")
    print(f"句 {VS.shape} | 块 {VC.shape}", flush=True)

    qvec: dict[str, np.ndarray] = {}
    for l in (CACHE / "qvec_bge_m3.jsonl").open(encoding="utf-8"):
        r = json.loads(l)
        qvec[r["q"]] = np.asarray(r["v"], dtype="float32")

    qs = [json.loads(l) for l in (RAW / "wixqa_expertwritten.jsonl").open(encoding="utf-8") if l.strip()][: args.limit_q]
    for i, q in enumerate(qs):
        q["qid"] = f"expertwritten-{i:04d}"

    by_art: dict[str, list[int]] = defaultdict(list)
    for i, s in enumerate(sent):
        by_art[s["article_id"]].append(i)
    sec_to_chunks: dict[str, list[int]] = defaultdict(list)
    for i, c in enumerate(ca1):
        sec_to_chunks[c["sec_id"]].append(i)

    # oracle：金标文章内与该题答案词重叠最高的句子，以及它所在的块
    oracles: dict[str, dict] = {}
    for q in qs:
        at = qtokens(q["answer"])
        best, bs = None, -1.0
        for a in q["article_ids"]:
            for i in by_art.get(a, []):
                sc = len(at & qtokens(sent[i]["body"])) / max(1, len(at))
                if sc > bs:
                    bs, best = sc, i
        oracles[q["qid"]] = {"sid": best,
                             "chunk_idx": sent[best]["chunk_idx"] if best is not None else None,
                             "sec_id": sent[best]["sec_id"] if best is not None else None}

    key = load_key() if args.mode == "dual" else ""
    acc = dict(n=0, hit_sent10=0, hit_sent30=0, sec_fed=0, chunk_fed=0, all_hit=0, any_hit=0,
               units=[], chars=[], secs=[], arts=[], vis=[])
    t0 = time.time()

    for qi, q in enumerate(qs, 1):
        qv = qvec[q["question"]]
        qv = qv / (np.linalg.norm(qv) or 1e-9)
        ss = VS @ qv
        sent_order = np.argsort(-ss, kind="stable")
        o = oracles[q["qid"]]

        if args.mode == "sent":
            order = sent_order[: args.topn].tolist()
            sec_score: dict[str, float] = {}
            for si in order:
                sid = sent[si]["sec_id"]
                sec_score[sid] = max(sec_score.get(sid, -9e9), float(ss[si]))
        else:
            # 句子 top-N 映射回块 ∪ 块向量 top-N
            sent_idx = sent_order[: args.topn].tolist()
            cs = VC @ qv
            chunk_idx = np.argsort(-cs, kind="stable")[: args.topn].tolist()
            pool: list[int] = []
            seen: set[int] = set()
            for si in sent_idx:
                ci = sent[si]["chunk_idx"]
                if ci not in seen:
                    seen.add(ci)
                    pool.append(ci)
            for ci in chunk_idx:
                if ci not in seen:
                    seen.add(ci)
                    pool.append(ci)
            scores = rerank(q["question"], [ca1[i]["text"][:4000] for i in pool], key)
            sec_score = {}
            for ci, sc in zip(pool, scores):
                sid = ca1[ci]["sec_id"]
                sec_score[sid] = max(sec_score.get(sid, -9e9), float(sc))

        # 按节分排序，累加整节至预算
        picked: list[str] = []
        total = 0
        for sid in sorted(sec_score, key=lambda x: -sec_score[x]):
            if len(picked) >= args.max_sections:
                break
            t = sec_text[sid]
            if total + len(t) > args.budget:
                continue
            picked.append(sid)
            total += len(t) + 1

        cov_chunks: set[int] = set()
        for sid in picked:
            cov_chunks.update(sec_to_chunks[sid])
        text = "\n".join(sec_text[s] for s in picked)
        arts = {sec_art[s] for s in picked}
        gold = set(q["article_ids"])

        # 答案句名次
        rank = int(np.where(sent_order == o["sid"])[0][0]) if o["sid"] is not None else 9999
        acc["hit_sent10"] += rank < 10
        acc["hit_sent30"] += rank < 30
        acc["sec_fed"] += o["sec_id"] in set(picked)
        acc["chunk_fed"] += o["chunk_idx"] is not None and o["chunk_idx"] in cov_chunks
        acc["all_hit"] += gold <= arts
        acc["any_hit"] += bool(gold & arts)
        acc["units"].append(len(picked))
        acc["chars"].append(len(text))
        acc["secs"].append(len(picked))
        acc["arts"].append(len(arts))
        acc["vis"].append(visible_ratio(q["answer"], text[: args.budget]))
        if qi % 20 == 0:
            print(f"  {qi}/{len(qs)} {time.time()-t0:.0f}s", flush=True)

    n = len(qs)
    vis = [x for x in acc["vis"] if not math.isnan(x)]
    res = {
        "mode": args.mode, "topn": args.topn, "n": n,
        "hit_sent10": acc["hit_sent10"] / n,
        "hit_sent30": acc["hit_sent30"] / n,
        "sec_fed": acc["sec_fed"] / n,
        "chunk_fed": acc["chunk_fed"] / n,
        "all_hit": acc["all_hit"] / n,
        "any_hit": acc["any_hit"] / n,
        "units": float(np.mean(acc["units"])),
        "chars": float(np.mean(acc["chars"])),
        "articles": float(np.mean(acc["arts"])),
        "visible": float(np.mean(vis)) if vis else None,
        "elapsed_s": round(time.time() - t0, 1),
    }
    print(f"\n[{args.mode} topn={args.topn}] n={n}")
    print(f"  答案句 top-10 {res['hit_sent10']:.3f} | top-30 {res['hit_sent30']:.3f}")
    print(f"  答案节喂入 {res['sec_fed']:.3f} | 答案块喂入 {res['chunk_fed']:.3f}")
    print(f"  全命中 {res['all_hit']:.3f} | 任中 {res['any_hit']:.3f}")
    print(f"  节 {res['units']:.1f} | 字符 {res['chars']:.0f} | 可见率 {res['visible']:.3f}")

    p = ROOT / args.out
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"→ {p}")


if __name__ == "__main__":
    main()
