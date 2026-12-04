"""15_paper3：论文 2611.20455 三条机制在 WixQA 上的离线验证。

step expand : LLM 只读问题，生成 Wix 专有词（补词），落盘可审计
step e1     : 补词 → 重新嵌入 query → 文章级全命中（两个 dense 索引）
step e2     : BM25 从 250 字块换成整节 + 标识符切分，比 bm25 单体与并集覆盖
step e3     : 多文档题诊断——缺的金标是"池里没有"还是"有但排在后"

用法：
    python src/exp_paper3.py expand
    python src/exp_paper3.py e1
    python src/exp_paper3.py e2
    python src/exp_paper3.py e3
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
OUT = ROOT / "runs" / "15_paper3"
OUT.mkdir(parents=True, exist_ok=True)
ENV = ROOT.parent / ".env"

EXP_FILE = CACHE / "exp_terms_qwen35_9b.jsonl"
EXP_MODEL = "Qwen/Qwen3.5-9B"
CHAT_URL = "https://api.siliconflow.cn/v1/chat/completions"

SYSTEM_PROMPT = (
    "You write search terms for a keyword search engine over Wix Help Center articles. "
    "Output only a comma-separated list of English terms."
)
USER_TEMPLATE = (
    "Question: {q}\n\n"
    "Write 8-12 terms the answer article probably contains and that a keyword search needs: "
    "exact Wix product names, feature names, interface labels in Title Case, plan names, "
    "error messages, or version numbers.\n"
    "Rules: no generic category words (plan, account, settings, page, option, feature, help, article); "
    "no full sentences; no explanation. Separate by commas."
)


# --------------------------------------------------------------------------- #
# 基础
# --------------------------------------------------------------------------- #
def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.open(encoding="utf-8") if l.strip()]


def load_key() -> str:
    key = os.environ.get("SILICONFLOW_API_KEY")
    if key:
        return key
    for line in ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith("SILICONFLOW_API_KEY="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("未找到 SILICONFLOW_API_KEY")


def load_vec(prefix: Path) -> np.ndarray:
    meta = json.loads(Path(str(prefix) + ".meta.json").read_text(encoding="utf-8"))
    v = np.fromfile(str(prefix) + ".f32", dtype="float32").reshape(meta["n"], meta["dim"])
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


TOK = re.compile(r"[a-z0-9]+")
WORD = re.compile(r"[A-Za-z0-9]+(?:[._\-/][A-Za-z0-9]+)*")
CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")


def tokenize_base(t: str) -> list[str]:
    return TOK.findall(t.lower())


def tokenize_split(t: str) -> list[str]:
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


class BM25:
    def __init__(self, docs: list[str], tok, k1: float = 1.5, b: float = 0.75):
        self.tok, self.k1, self.b = tok, k1, b
        self.N = len(docs)
        self.post: dict[str, tuple[array, array]] = {}
        self.dl = np.zeros(self.N, dtype="float32")
        for i, d in enumerate(docs):
            tf = Counter(tok(d))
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
        for t in self.tok(q):
            ent = self.post.get(t)
            if ent is None:
                continue
            ids, tfs = ent
            idf = self.idf(t)
            for doc, f in zip(ids, tfs):
                s[doc] += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * self.dl[doc] / avg))
        return s


def top_articles(scores: np.ndarray, ids: list[str], k: int = 10, scan: int = 3000) -> list[str]:
    """按分数降序，取前 k 篇不同文章（保序）。"""
    out: list[str] = []
    seen: set[str] = set()
    for i in np.argsort(-scores)[:scan]:
        a = ids[int(i)]
        if a in seen:
            continue
        seen.add(a)
        out.append(a)
        if len(out) >= k:
            break
    return out


def metrics(rows: list[dict], subset: str | None = None) -> dict:
    r = [x for x in rows if subset is None or x["subset"] == subset]
    n = len(r) or 1
    return {
        "n": len(r),
        "all_hit": sum(x["all_hit"] for x in r) / n,
        "any_hit": sum(x["any_hit"] for x in r) / n,
        "gold_in": sum(x["gold_in"] for x in r) / n,
    }


# --------------------------------------------------------------------------- #
# step expand
# --------------------------------------------------------------------------- #
def chat_once(q: str, key: str, retries: int = 5) -> str:
    body = {
        "model": EXP_MODEL,
        "temperature": 0,
        "max_tokens": 160,
        "enable_thinking": False,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": USER_TEMPLATE.format(q=q)},
        ],
    }
    req = urllib.request.Request(
        CHAT_URL,
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.loads(r.read())
            return (data["choices"][0]["message"].get("content") or "").strip()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(min(20, 1.8**attempt))
                continue
            raise
        except Exception:
            if attempt < retries - 1:
                time.sleep(min(20, 1.8**attempt))
                continue
            raise
    return ""


def parse_terms(raw: str) -> list[str]:
    parts = re.split(r"[,\n;]+", raw.replace("，", ","))
    out: list[str] = []
    seen: set[str] = set()
    for p in parts:
        t = p.strip().strip("\"'`-•*0123456789. ").strip()
        if not t or len(t) > 60 or len(t.split()) > 6:
            continue
        low = t.lower()
        if low in seen:
            continue
        seen.add(low)
        out.append(t)
        if len(out) >= 12:
            break
    return out


def step_expand(limit: int) -> None:
    qs = read_jsonl(RAW / "wixqa_expertwritten.jsonl")[:limit]
    done = {r["qid"]: r for r in read_jsonl(EXP_FILE)} if EXP_FILE.exists() else {}
    todo = [(i, q) for i, q in enumerate(qs) if f"expertwritten-{i:04d}" not in done]
    print(f"题 {len(qs)} | 已有 {len(done)} | 待跑 {len(todo)}", flush=True)
    if not todo:
        return
    key = load_key()

    def work(item):
        i, q = item
        raw = chat_once(q["question"], key)
        terms = parse_terms(raw)
        return {
            "qid": f"expertwritten-{i:04d}",
            "question": q["question"],
            "raw": raw,
            "terms": terms,
            "expanded": (" ".join(terms) + " " + q["question"]).strip(),
        }

    t0 = time.time()
    n = 0
    with EXP_FILE.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(work, it): it for it in todo}
        for fu in as_completed(futs):
            r = fu.result()
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            fh.flush()
            n += 1
            if n % 20 == 0:
                print(f"  {n}/{len(todo)} {time.time()-t0:.0f}s", flush=True)
    rows = read_jsonl(EXP_FILE)
    empty = [r for r in rows if not r["terms"]]
    print(f"完成 {n} 条 | 总 {len(rows)} | 空输出 {len(empty)} | 耗时 {time.time()-t0:.0f}s")


# --------------------------------------------------------------------------- #
# step e1
# --------------------------------------------------------------------------- #
def embed_texts(texts: list[str], batch: int = 32) -> np.ndarray:
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    import embed_bge_m3 as E

    key = load_key()
    out: list[list[float]] = []
    t0 = time.time()
    for s in range(0, len(texts), batch):
        out.extend(E.embed_batch(texts[s : s + batch], key, E.DEFAULT_BASE, "BAAI/bge-m3"))
        print(f"  embed {min(s+batch, len(texts))}/{len(texts)} {time.time()-t0:.0f}s", flush=True)
    v = np.asarray(out, dtype="float32")
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


def eval_index(name: str, V: np.ndarray, ids: list[str], qvecs: np.ndarray, qs: list[dict], k: int = 10) -> dict:
    rows = []
    for qv, q in zip(qvecs, qs):
        s = V @ qv
        arts = set(top_articles(s, ids, k))
        gold = set(q["article_ids"])
        rows.append(
            {
                "qid": q["qid"],
                "n_gold": len(gold),
                "subset": "multi" if len(gold) > 1 else "single",
                "all_hit": gold <= arts,
                "any_hit": bool(gold & arts),
                "gold_in": len(gold & arts),
            }
        )
    return {
        "index": name,
        "overall": metrics(rows),
        "single": metrics(rows, "single"),
        "multi": metrics(rows, "multi"),
        "rows": rows,
    }


def step_e1(limit: int) -> None:
    qs = read_jsonl(RAW / "wixqa_expertwritten.jsonl")[:limit]
    for i, q in enumerate(qs):
        q["qid"] = f"expertwritten-{i:04d}"
    exp = {r["qid"]: r for r in read_jsonl(EXP_FILE)}
    missing = [q["qid"] for q in qs if q["qid"] not in exp]
    if missing:
        raise SystemExit(f"补词缺失 {len(missing)} 条，先跑 step expand")

    ca1 = read_jsonl(CACHE / "chunks_ca1_250.jsonl")
    whole = read_jsonl(CACHE / "chunks_3000.jsonl")

    print("嵌入原始问题与补词后的问题（各 200 条）", flush=True)
    qv_orig = embed_texts([q["question"] for q in qs])
    qv_exp = embed_texts([exp[q["qid"]]["expanded"] for q in qs])

    v_ca1 = load_vec(CACHE / "emb_ca1_250")
    v_whole = load_vec(CACHE / "emb_bge_m3_3000_6221")
    ids_ca1 = [c["article_id"] for c in ca1]
    ids_whole = [c["article_id"] for c in whole]

    res = {}
    for tag, V, ids in (("ca1_chunk", v_ca1, ids_ca1), ("whole3000", v_whole, ids_whole)):
        for qt, qv in (("orig", qv_orig), ("expanded", qv_exp)):
            key = f"{tag}/{qt}"
            print(f"评测 {key}", flush=True)
            res[key] = eval_index(key, V, ids, qv, qs)

    # 逐题翻转（expanded vs orig，同一索引）
    flips = {}
    for tag in ("ca1_chunk", "whole3000"):
        a = {r["qid"]: r for r in res[f"{tag}/orig"]["rows"]}
        b = {r["qid"]: r for r in res[f"{tag}/expanded"]["rows"]}
        gain = [q for q in a if not a[q]["all_hit"] and b[q]["all_hit"]]
        loss = [q for q in a if a[q]["all_hit"] and not b[q]["all_hit"]]
        flips[tag] = {"gain": len(gain), "loss": len(loss), "gain_qids": gain, "loss_qids": loss}

    out = {"model": EXP_MODEL, "n_q": len(qs), "results": res, "flips": flips}
    (OUT / "e1_expand_dense.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n索引 / query      全命中  任中   （多文档 n=%d）" % res["ca1_chunk/orig"]["multi"]["n"])
    for key, r in res.items():
        print(
            f"{key:20s} {r['overall']['all_hit']:.3f}  {r['overall']['any_hit']:.3f}  "
            f"multi {r['multi']['all_hit']:.3f}/{r['multi']['any_hit']:.3f}  "
            f"single {r['single']['all_hit']:.3f}"
        )
    for tag, f in flips.items():
        print(f"{tag} 翻转：+{f['gain']} / -{f['loss']}")


# --------------------------------------------------------------------------- #
# step e2
# --------------------------------------------------------------------------- #
def step_e2(limit: int) -> None:
    qs = read_jsonl(RAW / "wixqa_expertwritten.jsonl")[:limit]
    for i, q in enumerate(qs):
        q["qid"] = f"expertwritten-{i:04d}"
    qvec = {r["q"]: np.asarray(r["v"], dtype="float32") for r in read_jsonl(CACHE / "qvec_bge_m3.jsonl")}
    ca1 = read_jsonl(CACHE / "chunks_ca1_250.jsonl")
    ca2 = read_jsonl(CACHE / "chunks_ca2_section.jsonl")
    ids1 = [c["article_id"] for c in ca1]
    ids2 = [c["article_id"] for c in ca2]
    V = load_vec(CACHE / "emb_ca1_250")

    t0 = time.time()
    print("建 BM25：chunk-base / section-base / section-split", flush=True)
    bm_chunk = BM25([c["text"] for c in ca1], tokenize_base)
    print(f"  chunk {time.time()-t0:.0f}s vocab={len(bm_chunk.post)}", flush=True)
    bm_sec_b = BM25([c["text"] for c in ca2], tokenize_base)
    print(f"  section-base {time.time()-t0:.0f}s vocab={len(bm_sec_b.post)}", flush=True)
    bm_sec_s = BM25([c["text"] for c in ca2], tokenize_split)
    print(f"  section-split {time.time()-t0:.0f}s vocab={len(bm_sec_s.post)}", flush=True)

    exp = {r["qid"]: r["expanded"] for r in read_jsonl(EXP_FILE)} if EXP_FILE.exists() else {}

    # 整篇：论文的 tuned lexical baseline 对应物
    kb = {str(r["id"]): r for r in read_jsonl(RAW / "wix_kb_corpus.jsonl")}
    art_ids = sorted(kb)
    art_texts = [kb[a]["contents"] for a in art_ids]
    bm_art = BM25(art_texts, tokenize_base)
    bm_art_s = BM25(art_texts, tokenize_split)
    print(f"  article-base {time.time()-t0:.0f}s vocab={len(bm_art.post)}", flush=True)

    stats = defaultdict(lambda: {"all": 0, "any": 0, "n": 0, "union_all": 0, "union_any": 0})
    detail = []
    for q in qs:
        qv = qvec[q["question"]]
        qv = qv / (np.linalg.norm(qv) or 1e-9)
        gold = set(q["article_ids"])
        vs = V @ qv
        var = set(top_articles(vs, ids1, 10))
        v_pool = set(top_articles(vs, ids1, 100))

        per = {"qid": q["qid"], "n_gold": len(gold), "variants": {}}
        arms = [
            ("chunk_base", bm_chunk, ids1, q["question"]),
            ("chunk_base_exp", bm_chunk, ids1, exp.get(q["qid"], q["question"])),
            ("section_base", bm_sec_b, ids2, q["question"]),
            ("section_split", bm_sec_s, ids2, q["question"]),
            ("section_split_exp", bm_sec_s, ids2, exp.get(q["qid"], q["question"])),
            ("article_base", bm_art, art_ids, q["question"]),
            ("article_split", bm_art_s, art_ids, q["question"]),
            ("article_split_exp", bm_art_s, art_ids, exp.get(q["qid"], q["question"])),
        ]
        for name, bm, ids, query in arms:
            sc = bm.scores(query)
            arts = set(top_articles(sc, ids, 10))
            pool = set(top_articles(sc, ids, 100))
            union = v_pool | pool
            key = name
            stats[key]["n"] += 1
            stats[key]["all"] += gold <= arts
            stats[key]["any"] += bool(gold & arts)
            stats[key]["union_all"] += gold <= union
            stats[key]["union_any"] += bool(gold & union)
            per["variants"][name] = {
                "all_hit": gold <= arts,
                "any_hit": bool(gold & arts),
                "union_all": gold <= union,
                "union_any": bool(gold & union),
            }
        stats["vector"]["n"] += 1
        stats["vector"]["all"] += gold <= var
        stats["vector"]["any"] += bool(gold & var)
        stats["vector"]["union_all"] += gold <= v_pool
        stats["vector"]["union_any"] += bool(gold & v_pool)
        detail.append(per)

    out = {}
    for k, s in stats.items():
        n = s["n"] or 1
        out[k] = {
            "all_hit": s["all"] / n,
            "any_hit": s["any"] / n,
            "union_all": s["union_all"] / n,
            "union_any": s["union_any"] / n,
            "n": s["n"],
        }
    (OUT / "e2_bm25_section.json").write_text(
        json.dumps({"summary": out, "detail": detail}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\n配置              全命中   任中   并集全命中  并集任中")
    for k, r in out.items():
        print(f"{k:16s} {r['all_hit']:.3f}   {r['any_hit']:.3f}   {r['union_all']:.3f}      {r['union_any']:.3f}")


# --------------------------------------------------------------------------- #
# step e3
# --------------------------------------------------------------------------- #
def first_ranks(scores: np.ndarray, ids: list[str], cap: int = 3000) -> dict[str, int]:
    """每篇文章首次出现的位置（1-based），最多扫 cap 个单元。"""
    out: dict[str, int] = {}
    for pos, i in enumerate(np.argsort(-scores)[:cap].tolist(), 1):
        a = ids[i]
        if a not in out:
            out[a] = pos
    return out


def step_e3(limit: int) -> None:
    qs = read_jsonl(RAW / "wixqa_expertwritten.jsonl")[:limit]
    for i, q in enumerate(qs):
        q["qid"] = f"expertwritten-{i:04d}"
    qvec = {r["q"]: np.asarray(r["v"], dtype="float32") for r in read_jsonl(CACHE / "qvec_bge_m3.jsonl")}
    ca1 = read_jsonl(CACHE / "chunks_ca1_250.jsonl")
    ids = [c["article_id"] for c in ca1]
    V = load_vec(CACHE / "emb_ca1_250")
    print("建 chunk BM25（诊断用）", flush=True)
    bm = BM25([c["text"] for c in ca1], tokenize_base)
    exp = {r["qid"]: r["expanded"] for r in read_jsonl(EXP_FILE)} if EXP_FILE.exists() else {}
    kb = {str(r["id"]): r for r in read_jsonl(RAW / "wix_kb_corpus.jsonl")}
    art_ids = sorted(kb)
    bm_best = BM25([kb[a]["contents"] for a in art_ids], tokenize_split)
    print("建 article-split BM25（最优词法臂）", flush=True)

    rows = []
    for q in qs:
        qv = qvec[q["question"]]
        qv = qv / (np.linalg.norm(qv) or 1e-9)
        gold = set(q["article_ids"])
        vs = V @ qv
        rank_v = first_ranks(vs, ids)
        top10 = set(top_articles(vs, ids, 10))
        bsc = bm.scores(q["question"])
        rank_b = first_ranks(bsc, ids)
        bsc2 = bm_best.scores(exp.get(q["qid"], q["question"]))
        rank_b2 = first_ranks(bsc2, art_ids)
        missing = gold - top10
        ms = []
        for a in missing:
            vr = rank_v.get(a)
            br = rank_b.get(a)
            br2 = rank_b2.get(a)
            ms.append(
                {
                    "article_id": a,
                    "rank_vector": vr,
                    "rank_bm25": br,
                    "rank_bm25_best": br2,
                    "in_pool100": (vr is not None and vr <= 100) or (br is not None and br <= 100),
                    "in_pool100_best": (vr is not None and vr <= 100) or (br2 is not None and br2 <= 100),
                    "in_top30": (vr is not None and vr <= 30) or (br is not None and br <= 30),
                }
            )
        rows.append(
            {
                "qid": q["qid"],
                "n_gold": len(gold),
                "all_hit": gold <= top10,
                "any_hit": bool(gold & top10),
                "missing": ms,
            }
        )

    def bucket(rank):
        if rank is None:
            return ">3000"
        for hi in (20, 50, 100, 300, 1000, 3000):
            if rank <= hi:
                return f"<={hi}"
        return ">3000"

    summary = {}
    for name, cond in (("all", lambda r: True), ("single", lambda r: r["n_gold"] == 1), ("multi", lambda r: r["n_gold"] > 1)):
        rr = [r for r in rows if cond(r)]
        miss = [m for r in rr for m in r["missing"]]
        summary[name] = {
            "n_q": len(rr),
            "all_hit": sum(r["all_hit"] for r in rr) / max(1, len(rr)),
            "any_hit": sum(r["any_hit"] for r in rr) / max(1, len(rr)),
            "missing_articles": len(miss),
            "in_pool100_share": sum(m["in_pool100"] for m in miss) / max(1, len(miss)),
            "in_pool100_best_share": sum(m["in_pool100_best"] for m in miss) / max(1, len(miss)),
            "in_top30_share": sum(m["in_top30"] for m in miss) / max(1, len(miss)),
            "buckets": dict(Counter(bucket(m["rank_vector"]) for m in miss)),
            "median_rank_vector": float(np.median([m["rank_vector"] for m in miss if m["rank_vector"]])) if any(m["rank_vector"] for m in miss) else None,
        }
    (OUT / "e3_multidoc.json").write_text(
        json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    for k, s in summary.items():
        print(
            f"{k:6s} n={s['n_q']:3d} 全命中 {s['all_hit']:.3f} 任中 {s['any_hit']:.3f} | "
            f"缺 {s['missing_articles']} 篇，池内 {s['in_pool100_share']:.2f}（最优词法 {s['in_pool100_best_share']:.2f}），"
            f"top30 内 {s['in_top30_share']:.2f}"
        )
        print(f"       向量名次分布 {s['buckets']}")


# --------------------------------------------------------------------------- #
# step e4：非对称输入 + RRF
# --------------------------------------------------------------------------- #
def rrf_merge(lists: list[list[str]], weights: list[float], k: int = 60, depth: int = 100) -> list[str]:
    score: dict[str, float] = defaultdict(float)
    for lst, w in zip(lists, weights):
        for r, a in enumerate(lst[:depth], 1):
            score[a] += w / (k + r)
    return [a for a, _ in sorted(score.items(), key=lambda x: -x[1])]


def article_ranks(scores: np.ndarray, ids: list[str], depth: int = 100) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for i in np.argsort(-scores)[: depth * 6]:
        a = ids[int(i)]
        if a in seen:
            continue
        seen.add(a)
        out.append(a)
        if len(out) >= depth:
            break
    return out


def step_e4(limit: int) -> None:
    qs = read_jsonl(RAW / "wixqa_expertwritten.jsonl")[:limit]
    for i, q in enumerate(qs):
        q["qid"] = f"expertwritten-{i:04d}"
    exp = {r["qid"]: r["expanded"] for r in read_jsonl(EXP_FILE)}
    qvec_o = {r["q"]: np.asarray(r["v"], dtype="float32") for r in read_jsonl(CACHE / "qvec_bge_m3.jsonl")}
    qp = CACHE / "qvec_exp_bge_m3.jsonl"
    if qp.exists():
        qvec_e = {r["q"]: np.asarray(r["v"], dtype="float32") for r in read_jsonl(qp)}
    else:
        print("嵌入补词后的问题", flush=True)
        v = embed_texts([exp[q["qid"]] for q in qs])
        qvec_e = {}
        with qp.open("w", encoding="utf-8") as fh:
            for q, vec in zip(qs, v):
                qvec_e[exp[q["qid"]]] = vec
                fh.write(json.dumps({"q": exp[q["qid"]], "v": vec.tolist()}, ensure_ascii=False) + "\n")

    ca1 = read_jsonl(CACHE / "chunks_ca1_250.jsonl")
    ids1 = [c["article_id"] for c in ca1]
    V = load_vec(CACHE / "emb_ca1_250")
    kb = {str(r["id"]): r for r in read_jsonl(RAW / "wix_kb_corpus.jsonl")}
    art_ids = sorted(kb)
    texts = [kb[a]["contents"] for a in art_ids]
    bm_b = BM25(texts, tokenize_split)
    bm_e = BM25(texts, tokenize_split)

    arms = ["dense_orig", "dense_exp", "bm25_orig", "bm25_exp", "rrf_sym", "rrf_asym", "rrf_asym_w15", "rrf_asym_wb15", "rrf_asym_wb20"]
    hits = {a: {"all": 0, "any": 0} for a in arms}
    detail = []
    for q in qs:
        gold = set(q["article_ids"])
        qo = qvec_o[q["question"]]
        qo = qo / (np.linalg.norm(qo) or 1e-9)
        d_o = article_ranks(V @ qo, ids1)
        qe = qvec_e[exp[q["qid"]]]
        qe = qe / (np.linalg.norm(qe) or 1e-9)
        d_e = article_ranks(V @ qe, ids1)
        b_o = article_ranks(bm_b.scores(q["question"]), art_ids)
        b_e = article_ranks(bm_e.scores(exp[q["qid"]]), art_ids)

        sets = {
            "dense_orig": set(d_o[:10]),
            "dense_exp": set(d_e[:10]),
            "bm25_orig": set(b_o[:10]),
            "bm25_exp": set(b_e[:10]),
            "rrf_sym": set(rrf_merge([d_e, b_e], [1.0, 1.0])[:10]),
            "rrf_asym": set(rrf_merge([d_o, b_e], [1.0, 1.0])[:10]),
            "rrf_asym_w15": set(rrf_merge([d_o, b_e], [1.5, 1.0])[:10]),
            "rrf_asym_wb15": set(rrf_merge([d_o, b_e], [1.0, 1.5])[:10]),
            "rrf_asym_wb20": set(rrf_merge([d_o, b_e], [1.0, 2.0])[:10]),
        }
        row = {"qid": q["qid"], "n_gold": len(gold)}
        for a, sel in sets.items():
            ok_all = gold <= sel
            hits[a]["all"] += ok_all
            hits[a]["any"] += bool(gold & sel)
            row[a] = ok_all
        detail.append(row)

    summary = {a: {"all_hit": v["all"] / len(qs), "any_hit": v["any"] / len(qs)} for a, v in hits.items()}
    (OUT / "e4_asym_rrf.json").write_text(
        json.dumps({"summary": summary, "detail": detail}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\n臂                     全命中   任中")
    for a in arms:
        print(f"{a:20s} {summary[a]['all_hit']:.3f}   {summary[a]['any_hit']:.3f}")


# --------------------------------------------------------------------------- #
# step e5：池外案例逐条导出
# --------------------------------------------------------------------------- #
def step_e5(limit: int) -> None:
    qs = read_jsonl(RAW / "wixqa_expertwritten.jsonl")[:limit]
    for i, q in enumerate(qs):
        q["qid"] = f"expertwritten-{i:04d}"
    e3 = json.loads((OUT / "e3_multidoc.json").read_text(encoding="utf-8"))
    exp = {r["qid"]: r["expanded"] for r in read_jsonl(EXP_FILE)}
    qvec = {r["q"]: np.asarray(r["v"], dtype="float32") for r in read_jsonl(CACHE / "qvec_bge_m3.jsonl")}
    ca1 = read_jsonl(CACHE / "chunks_ca1_250.jsonl")
    ca2 = read_jsonl(CACHE / "chunks_ca2_section.jsonl")
    ids1 = [c["article_id"] for c in ca1]
    V = load_vec(CACHE / "emb_ca1_250")
    kb = {str(r["id"]): r for r in read_jsonl(RAW / "wix_kb_corpus.jsonl")}
    art_ids = sorted(kb)
    bm = BM25([kb[a]["contents"] for a in art_ids], tokenize_split)
    bm_exp = BM25([kb[a]["contents"] for a in art_ids], tokenize_split)
    title = {}
    for c in ca2:
        title.setdefault(c["article_id"], c["path"].split(" > ")[0])

    def top_titles(scores, ids, k=5):
        out = []
        seen = set()
        for i in np.argsort(-scores)[:3000]:
            a = ids[int(i)]
            if a in seen:
                continue
            seen.add(a)
            out.append({"article_id": a, "title": title.get(a, ""), "score": round(float(scores[int(i)]), 2)})
            if len(out) >= k:
                break
        return out

    cases = []
    by_q = {q["qid"]: q for q in qs}
    for row in e3["rows"]:
        for m in row["missing"]:
            if m["in_pool100"]:
                continue  # 只导池外的
            q = by_q[row["qid"]]
            qo = qvec[q["question"]]
            qo = qo / (np.linalg.norm(qo) or 1e-9)
            vs = V @ qo
            bs = bm.scores(q["question"])
            be = bm_exp.scores(exp[q["qid"]])
            a = m["article_id"]
            cases.append(
                {
                    "qid": q["qid"],
                    "question": q["question"],
                    "answer": q["answer"][:400],
                    "n_gold": row["n_gold"],
                    "gold_ids": q["article_ids"],
                    "missing_article_id": a,
                    "missing_title": title.get(a, ""),
                    "missing_chars": len(kb[a]["contents"]),
                    "missing_head": kb[a]["contents"][:500],
                    "rank_vector": m["rank_vector"],
                    "rank_bm25": m["rank_bm25"],
                    "rank_bm25_best": m["rank_bm25_best"],
                    "top5_vector": top_titles(vs, ids1),
                    "top5_bm25": top_titles(bs, art_ids),
                    "top5_bm25_exp": top_titles(be, art_ids),
                }
            )

    (OUT / "e5_out_of_pool.json").write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [f"# 池外案例（共 {len(cases)} 条）\n"]
    for i, c in enumerate(cases, 1):
        lines.append(f"\n## {i}. {c['qid']}｜金标 {c['n_gold']} 篇")
        lines.append(f"- 问题：{c['question']}")
        lines.append(f"- 参考答案前 400 字：{c['answer']}")
        lines.append(f"- 丢失文章：{c['missing_title']}（{c['missing_chars']} 字）")
        lines.append(f"- 名次：vector={c['rank_vector']} / bm25={c['rank_bm25']} / bm25_exp={c['rank_bm25_best']}")
        lines.append(f"- 文章开头：{c['missing_head']}")
        lines.append("- 向量 top5：" + "；".join(t["title"] for t in c["top5_vector"]))
        lines.append("- BM25 top5：" + "；".join(t["title"] for t in c["top5_bm25"]))
        lines.append("- BM25+补词 top5：" + "；".join(t["title"] for t in c["top5_bm25_exp"]))
    (OUT / "e5_dump.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"池外案例 {len(cases)} 条 → runs/15_paper3/e5_dump.md")


# --------------------------------------------------------------------------- #
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["expand", "e1", "e2", "e3", "e4", "e5"])
    ap.add_argument("--limit", type=int, default=200)
    args = ap.parse_args()
    {"expand": step_expand, "e1": step_e1, "e2": step_e2, "e3": step_e3, "e4": step_e4, "e5": step_e5}[args.step](args.limit)


if __name__ == "__main__":
    main()
