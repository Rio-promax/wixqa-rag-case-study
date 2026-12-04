"""16：用 DeepSeek-V4.1-Flash 做补词，和 Qwen3.5-9B 对照。

同一份冻结 prompt、同样 200 题、同样索引，只换生成模型。
评测三件事：
1. 整篇 BM25（标识符切分）+ DS 补词 → 全命中
2. dense + DS 补词 → 全命中（验证“补词伤向量”是不是模型无关）
3. dense 原句 + BM25 DS 补词 → RRF（验证非对称融合是否仍成立）

用法：
    python src/exp_deepseek_terms.py
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import exp_paper3 as P  # noqa: E402
from bm25_index import ArticleBM25, load_kb  # noqa: E402

CACHE = ROOT / "data" / "cache"
RAW = ROOT / "data" / "raw"
OUT = ROOT / "runs" / "16_deepseek_terms"
OUT.mkdir(parents=True, exist_ok=True)
EXP_FILE = CACHE / "exp_terms_deepseek_v41.jsonl"
MODEL = "deepseek-ai/DeepSeek-V4.1-Flash"
URL = "https://api.siliconflow.cn/v1/chat/completions"


def chat_once(q: str, key: str, retries: int = 5) -> dict:
    body = {
        "model": MODEL,
        "temperature": 0,
        "max_tokens": 160,
        "enable_thinking": False,
        "messages": [
            {"role": "system", "content": P.SYSTEM_PROMPT},
            {"role": "user", "content": P.USER_TEMPLATE.format(q=q)},
        ],
    }
    req = urllib.request.Request(
        URL,
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.loads(r.read())
            return {
                "content": (data["choices"][0]["message"].get("content") or "").strip(),
                "usage": data.get("usage", {}),
            }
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
    return {"content": "", "usage": {}}


def expand(limit: int = 200) -> None:
    qs = P.read_jsonl(RAW / "wixqa_expertwritten.jsonl")[:limit]
    done = {r["qid"]: r for r in P.read_jsonl(EXP_FILE)} if EXP_FILE.exists() else {}
    todo = [(i, q) for i, q in enumerate(qs) if f"expertwritten-{i:04d}" not in done]
    print(f"题 {len(qs)} | 已有 {len(done)} | 待跑 {len(todo)}")
    if not todo:
        return
    key = P.load_key()

    def work(item):
        i, q = item
        r = chat_once(q["question"], key)
        terms = P.parse_terms(r["content"])
        return {
            "qid": f"expertwritten-{i:04d}",
            "question": q["question"],
            "raw": r["content"],
            "terms": terms,
            "expanded": (" ".join(terms) + " " + q["question"]).strip(),
            "usage": r["usage"],
        }

    t0 = time.time()
    n = 0
    with EXP_FILE.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(work, it): it for it in todo}
        for fu in as_completed(futs):
            fh.write(json.dumps(fu.result(), ensure_ascii=False) + "\n")
            fh.flush()
            n += 1
            if n % 40 == 0:
                print(f"  {n}/{len(todo)} {time.time()-t0:.0f}s")
    rows = P.read_jsonl(EXP_FILE)
    tok = sum(r.get("usage", {}).get("total_tokens", 0) for r in rows)
    print(f"完成 {len(rows)} 条 | 空输出 {sum(1 for r in rows if not r['terms'])} | 总 token {tok} | {time.time()-t0:.0f}s")


def evaluate(limit: int = 200) -> None:
    qs = P.read_jsonl(RAW / "wixqa_expertwritten.jsonl")[:limit]
    for i, q in enumerate(qs):
        q["qid"] = f"expertwritten-{i:04d}"
    exp = {r["qid"]: r for r in P.read_jsonl(EXP_FILE)}

    ids_kb, texts_kb = load_kb()
    bm = ArticleBM25(ids_kb, texts_kb)
    ca1 = P.read_jsonl(CACHE / "chunks_ca1_250.jsonl")
    ids1 = [c["article_id"] for c in ca1]
    V = P.load_vec(CACHE / "emb_ca1_250")
    qvec_o = {r["q"]: np.asarray(r["v"], dtype="float32") for r in P.read_jsonl(CACHE / "qvec_bge_m3.jsonl")}

    print("嵌入 DS 补词后的问题", flush=True)
    qv_ds = P.embed_texts([exp[q["qid"]]["expanded"] for q in qs])

    arms = ["dense_orig", "dense_ds", "bm25_ds", "rrf_asym", "rrf_asym_w15"]
    hits = {a: {"all": 0, "any": 0} for a in arms}
    detail = []
    for q, qd in zip(qs, qv_ds):
        gold = set(q["article_ids"])
        qo = qvec_o[q["question"]]
        qo = qo / (np.linalg.norm(qo) or 1e-9)
        qd = qd / (np.linalg.norm(qd) or 1e-9)
        d_o = P.article_ranks(V @ qo, ids1)
        d_ds = P.article_ranks(V @ qd, ids1)
        b_ds = P.article_ranks(bm.scores(exp[q["qid"]]["expanded"]), ids_kb)
        sets = {
            "dense_orig": set(d_o[:10]),
            "dense_ds": set(d_ds[:10]),
            "bm25_ds": set(b_ds[:10]),
            "rrf_asym": set(P.rrf_merge([d_o, b_ds], [1.0, 1.0])[:10]),
            "rrf_asym_w15": set(P.rrf_merge([d_o, b_ds], [1.5, 1.0])[:10]),
        }
        row = {"qid": q["qid"]}
        for a, sel in sets.items():
            ok = gold <= sel
            hits[a]["all"] += ok
            hits[a]["any"] += bool(gold & sel)
            row[a] = ok
        detail.append(row)

    summary = {a: {"all_hit": v["all"] / len(qs), "any_hit": v["any"] / len(qs)} for a, v in hits.items()}
    out = {
        "model": MODEL,
        "n_q": len(qs),
        "summary": summary,
        "qwen_ref": {"bm25_article_split_exp": 0.630, "rrf_asym": 0.745, "rrf_asym_w15": 0.755},
        "detail": detail,
    }
    (OUT / "results.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n臂                     全命中   任中")
    for a in arms:
        print(f"{a:20s} {summary[a]['all_hit']:.3f}   {summary[a]['any_hit']:.3f}")


if __name__ == "__main__":
    expand()
    evaluate()
