"""在 v3 结构切分产物上构建方案 A（结构父子流）与方案 B（优化滑窗流）的索引、检索、重排与离线评测。

产物：
- data/cache/ab_v3_qexp_p60.jsonl           60 题 BM25 补词缓存（优先对齐复用 17_subagent_terms）
- data/cache/v3_A_l1.jsonl / v3_A_l2.jsonl   方案 A 的 L1 / L2 元数据
- data/cache/emb_v3_A_{l0,l1,l2}.{f32,meta.json}  方案 A 三层 BGE-M3 向量
- data/cache/v3_B_win.jsonl                  方案 B 滑窗元数据
- data/cache/emb_v3_B_win.{f32,meta.json}    方案 B 滑窗 BGE-M3 向量
- data/cache/rerank_v3_{A,B}_p60.jsonl       Qwen3-Reranker-8B 原始打分缓存
- data/cache/ctx_ab_v3_{A,B}_p60.jsonl       兼容 run_agent13.py --ctx-file 的上下文文件
- data/cache/ab_v3_metrics_p60.json          probe60 离线召回/重排指标汇总

用法：
    python src/build_ab_v3_ctx.py
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import threading
import time
from array import array
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from bm25_index import tokenize_split  # noqa: E402
from metrics import retrieval_hit, retrieval_recall  # noqa: E402

CACHE = ROOT / "data" / "cache"
RAW = ROOT / "data" / "raw"
ENV_PATH = ROOT.parent / ".env"

PROBE60_PATH = ROOT / "runs" / "index" / "probe60.jsonl"
TERMS17_PATH = ROOT / "runs" / "17_subagent_terms" / "terms.jsonl"
QVEC_PATH = CACHE / "qvec_bge_m3.jsonl"
V3_CHUNKS_PATH = CACHE / "chunks_struct_v3_t300.jsonl"

EMBED_MODEL = "BAAI/bge-m3"
RERANK_MODEL = "Qwen/Qwen3-Reranker-8B"
DEEPSEEK_BASE = "https://api.deepseek.com/v1"
DEEPSEEK_MODEL = "deepseek-flash"

_tls = threading.local()


# --------------------------------------------------------------------------- #
# 配置与 HTTP 工具
# --------------------------------------------------------------------------- #
def _read_dotenv() -> dict[str, str]:
    out: dict[str, str] = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip().strip("\"'")
    return out


def load_sf_config() -> tuple[str, str]:
    env = _read_dotenv()
    key = os.environ.get("SILICONFLOW_API_KEY") or env.get("SILICONFLOW_API_KEY", "")
    base = (
        os.environ.get("SILICONFLOW_BASE_URL")
        or env.get("SILICONFLOW_BASE_URL")
        or "https://api.siliconflow.cn/v1"
    ).rstrip("/")
    if not key:
        raise SystemExit("未找到 SILICONFLOW_API_KEY（系统环境变量或 ../.env）")
    return key, base


def get_httpx_client(timeout: float = 120.0) -> httpx.Client:
    cli = getattr(_tls, "client", None)
    if cli is None or cli.is_closed:
        cli = httpx.Client(trust_env=False, timeout=timeout)
        _tls.client = cli
    return cli


def embed_batch(
    texts: list[str],
    key: str,
    base: str,
    model: str = EMBED_MODEL,
    retries: int = 10,
) -> list[list[float]]:
    cli = get_httpx_client(120.0)
    payload_texts = [t[:6000] if t else " " for t in texts]
    for attempt in range(retries):
        try:
            resp = cli.post(
                f"{base}/embeddings",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={"model": model, "input": payload_texts, "encoding_format": "float"},
            )
            if resp.status_code == 200:
                data = resp.json()
                items = sorted(data["data"], key=lambda d: d["index"])
                return [d["embedding"] for d in items]
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                wait = (15.0 + attempt * 5.0) if resp.status_code == 429 else min(30.0, 1.8 ** attempt)
                time.sleep(wait)
                continue
            if resp.status_code == 400 and len(texts) > 1:
                mid = len(texts) // 2
                return embed_batch(texts[:mid], key, base, model, retries) + embed_batch(
                    texts[mid:], key, base, model, retries
                )
            raise RuntimeError(f"Embed HTTP {resp.status_code}: {resp.text[:300]}")
        except RuntimeError:
            raise
        except Exception as e:  # noqa: BLE001
            if attempt < retries - 1:
                time.sleep(min(30.0, 1.8 ** attempt))
                continue
            raise RuntimeError(f"Embed 失败: {e}") from e
    raise RuntimeError("Embed 重试耗尽")


def rerank_docs(
    query: str,
    docs: list[str],
    key: str,
    base: str,
    model: str = RERANK_MODEL,
    retries: int = 8,
) -> list[float]:
    """返回与 docs 等长的 relevance_score 列表；若超长返回 400/413 则自动二分合并。"""
    if not docs:
        return []
    cli = get_httpx_client(180.0)
    payload_docs = [d[:6000] for d in docs]
    for attempt in range(retries):
        try:
            resp = cli.post(
                f"{base}/rerank",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "query": query,
                    "documents": payload_docs,
                    "top_n": len(payload_docs),
                    "return_documents": False,
                },
            )
            if resp.status_code == 200:
                scores = [0.0] * len(docs)
                for item in resp.json()["results"]:
                    scores[int(item["index"])] = float(item.get("relevance_score", 0.0))
                return scores
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                wait = (15.0 + attempt * 5.0) if resp.status_code == 429 else min(30.0, 1.8 ** attempt)
                time.sleep(wait)
                continue
            if resp.status_code in (400, 413) and len(docs) > 1:
                mid = len(docs) // 2
                return rerank_docs(query, docs[:mid], key, base, model, retries) + rerank_docs(
                    query, docs[mid:], key, base, model, retries
                )
            raise RuntimeError(f"Rerank HTTP {resp.status_code}: {resp.text[:300]}")
        except RuntimeError:
            raise
        except Exception as e:  # noqa: BLE001
            if attempt < retries - 1:
                time.sleep(min(30.0, 1.8 ** attempt))
                continue
            raise RuntimeError(f"Rerank 失败: {e}") from e
    raise RuntimeError("Rerank 重试耗尽")


def test_sf_connectivity(key: str, base: str) -> None:
    vec = embed_batch(["connectivity probe"], key, base, EMBED_MODEL)
    assert len(vec) == 1 and len(vec[0]) == 1024, f"异常向量维度: {len(vec[0])}"
    sc = rerank_docs("How do I accept payments?", ["Wix Payments accepts cards.", "Change site font."], key, base)
    assert len(sc) == 2 and sc[0] > sc[1], f"Rerank 探针打分异常: {sc}"
    print(f"[连通性] SiliconFlow {EMBED_MODEL}(dim={len(vec[0])}) & {RERANK_MODEL}(scores={[round(x, 4) for x in sc]}) OK", flush=True)


# --------------------------------------------------------------------------- #
# 并发向量化与持久化缓存
# --------------------------------------------------------------------------- #
def build_or_load_embeddings(
    texts: list[str],
    prefix: Path,
    key: str,
    base: str,
    batch_size: int = 32,
    workers: int = 16,
    part_size: int = 1600,
) -> np.ndarray:
    f32_path = prefix.with_suffix(".f32")
    meta_path = prefix.with_suffix(".meta.json")
    n = len(texts)
    if f32_path.exists() and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if int(meta["n"]) == n and f32_path.stat().st_size == n * int(meta["dim"]) * 4:
            arr = np.fromfile(f32_path, dtype="float32").reshape(n, int(meta["dim"]))
            norms = np.maximum(np.linalg.norm(arr, axis=1, keepdims=True), 1e-9)
            print(f"[embed] 命中缓存 {prefix.name}: {arr.shape}", flush=True)
            return arr / norms

    prefix.parent.mkdir(parents=True, exist_ok=True)
    dim = len(embed_batch([texts[0]], key, base, EMBED_MODEL)[0])
    parts = [(s, min(s + part_size, n)) for s in range(0, n, part_size)]
    todo = [
        (i, a, b, prefix.with_suffix(f".part{i:04d}.f32"))
        for i, (a, b) in enumerate(parts)
    ]
    pending = [
        t for t in todo if not (t[3].exists() and t[3].stat().st_size == (t[2] - t[1]) * dim * 4)
    ]
    print(f"[embed] {prefix.name}: n={n} dim={dim} | parts={len(parts)} pending={len(pending)} batch={batch_size} workers={workers}", flush=True)

    if pending:
        lock = threading.Lock()
        done_cnt = [0]
        total_todo = sum(b - a for _, a, b, _ in pending)
        t0 = time.time()

        def run_part(item: tuple[int, int, int, Path]) -> None:
            _, a, b, part_path = item
            buf = array("f")
            for s in range(a, b, batch_size):
                batch = texts[s : min(s + batch_size, b)]
                for vec in embed_batch(batch, key, base, EMBED_MODEL):
                    if len(vec) != dim:
                        raise RuntimeError(f"维度不一致 {len(vec)} != {dim}")
                    buf.extend(vec)
            tmp = part_path.with_suffix(".tmp")
            with tmp.open("wb") as fh:
                fh.write(buf.tobytes())
            tmp.replace(part_path)
            with lock:
                done_cnt[0] += b - a
                elapsed = time.time() - t0
                print(f"  [{prefix.name}] {done_cnt[0]}/{total_todo} ({elapsed:.1f}s)", flush=True)

        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(run_part, item) for item in pending]
            for fu in as_completed(futs):
                fu.result()

    t_merge = time.time()
    tmp_full = f32_path.with_suffix(".f32.tmp")
    with tmp_full.open("wb") as fh:
        for i, _, _, part_path in todo:
            fh.write(part_path.read_bytes())
    tmp_full.replace(f32_path)
    meta = {
        "model": EMBED_MODEL,
        "n": n,
        "dim": dim,
        "bytes": n * dim * 4,
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    arr = np.fromfile(f32_path, dtype="float32").reshape(n, dim)
    norms = np.maximum(np.linalg.norm(arr, axis=1, keepdims=True), 1e-9)
    print(f"[embed] 完成 {prefix.name}: {arr.shape} (merge {time.time()-t_merge:.1f}s)", flush=True)
    return arr / norms


# --------------------------------------------------------------------------- #
# BM25 检索器（标识符切分）
# --------------------------------------------------------------------------- #
class ChunkBM25:
    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.N = len(texts)
        post_ids: dict[str, list[int]] = defaultdict(list)
        post_tfs: dict[str, list[int]] = defaultdict(list)
        self.dl = np.zeros(self.N, dtype="float32")
        for i, d in enumerate(texts):
            tf = Counter(tokenize_split(d))
            self.dl[i] = sum(tf.values())
            for t, f in tf.items():
                post_ids[t].append(i)
                post_tfs[t].append(f)
        self.avgdl = float(self.dl.mean()) or 1.0
        self.post: dict[str, tuple[np.ndarray, np.ndarray, float]] = {}
        for t, ids in post_ids.items():
            id_arr = np.asarray(ids, dtype=np.int32)
            tf_arr = np.asarray(post_tfs[t], dtype=np.float32)
            n = len(id_arr)
            idf = math.log((self.N - n + 0.5) / (n + 0.5) + 1.0)
            self.post[t] = (id_arr, tf_arr, idf)

    def topk(self, query: str, k: int = 150) -> list[int]:
        s = np.zeros(self.N, dtype=np.float32)
        k1, b, avg = self.k1, self.b, self.avgdl
        for t in tokenize_split(query):
            ent = self.post.get(t)
            if ent is None:
                continue
            ids, tfs, idf = ent
            dl_sub = self.dl[ids]
            contrib = idf * tfs * (k1 + 1.0) / (tfs + k1 * (1.0 - b + b * dl_sub / avg))
            s[ids] += contrib
        if k >= self.N:
            return np.argsort(-s, kind="stable").tolist()
        cand = np.argpartition(-s, k)[:k]
        cand = cand[np.argsort(-s[cand], kind="stable")]
        return cand.tolist()


# --------------------------------------------------------------------------- #
# 通用文本拼接与数据准备
# --------------------------------------------------------------------------- #
def render_common_prefix(chunks: list[dict]) -> str:
    """窗口/连续段拼接：仅在 path 变化时贴一次 [path]，其余仅拼 body。"""
    parts: list[str] = []
    prev_path: str | None = None
    for c in chunks:
        p = c["path"]
        b = c["body"]
        if p != prev_path:
            parts.append(f"[{p}] {b}")
            prev_path = p
        else:
            parts.append(b)
    return "\n".join(parts)


def load_probe60() -> list[dict]:
    qids = [json.loads(l)["qid"] for l in PROBE60_PATH.open(encoding="utf-8") if l.strip()]
    ew = [json.loads(l) for l in RAW.joinpath("wixqa_expertwritten.jsonl").open(encoding="utf-8") if l.strip()]
    by_qid = {f"expertwritten-{i:04d}": q for i, q in enumerate(ew)}
    out = []
    for qid in qids:
        row = dict(by_qid[qid])
        row["qid"] = qid
        out.append(row)
    return out


def prepare_qexp(qs: list[dict]) -> dict[str, dict]:
    """优先复用 runs/17_subagent_terms/terms.jsonl 补词；缺题再用 deepseek-flash 现算。"""
    out_path = CACHE / "ab_v3_qexp_p60.jsonl"
    cached: dict[str, dict] = {}
    if out_path.exists():
        for l in out_path.open(encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                if r.get("expanded"):
                    cached[r["qid"]] = r
    if all(q["qid"] in cached for q in qs):
        print(f"[qexp] 命中缓存 {out_path.name} ({len(qs)}/60)", flush=True)
        return cached

    t17 = {}
    if TERMS17_PATH.exists():
        for l in TERMS17_PATH.open(encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                t17[r["qid"]] = r

    missing = [q for q in qs if q["qid"] not in cached and q["qid"] not in t17]
    if missing:
        ds_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        if not ds_key:
            raise SystemExit(f"补词缺少 {len(missing)} 题且未找到 DEEPSEEK_API_KEY")
        from exp_subagent_terms import SYSTEM_PROMPT, USER_TEMPLATE, build_expanded, drop_question_echo, parse_terms

        cli = get_httpx_client(120.0)
        for q in missing:
            resp = cli.post(
                f"{DEEPSEEK_BASE}/chat/completions",
                headers={"Authorization": f"Bearer {ds_key}", "Content-Type": "application/json"},
                json={
                    "model": DEEPSEEK_MODEL,
                    "temperature": 0,
                    "max_tokens": 260,
                    "thinking": {"type": "disabled"},
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": USER_TEMPLATE.format(q=q["question"])},
                    ],
                },
            )
            resp.raise_for_status()
            raw = resp.json()["choices"][0]["message"]["content"].strip()
            terms = drop_question_echo(parse_terms(raw), q["question"])
            cached[q["qid"]] = {
                "qid": q["qid"],
                "question": q["question"],
                "terms": terms,
                "expanded": build_expanded(terms, q["question"]),
                "source": DEEPSEEK_MODEL,
            }

    ordered = []
    for q in qs:
        qid = q["qid"]
        if qid in cached:
            row = cached[qid]
        else:
            src = t17[qid]
            row = {
                "qid": qid,
                "question": q["question"],
                "terms": src["terms"],
                "expanded": src["expanded"],
                "source": "runs/17_subagent_terms/terms.jsonl",
            }
            cached[qid] = row
        ordered.append(row)

    with out_path.open("w", encoding="utf-8") as fh:
        for r in ordered:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"[qexp] 已对齐并缓存 60 题补词 → {out_path.name}", flush=True)
    return cached


def load_query_vectors(qs: list[dict], key: str, base: str) -> dict[str, np.ndarray]:
    qvec: dict[str, np.ndarray] = {}
    if QVEC_PATH.exists():
        for l in QVEC_PATH.open(encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                v = np.asarray(r["v"], dtype="float32")
                qvec[r["q"]] = v / (np.linalg.norm(v) or 1e-9)
    missing = [q["question"] for q in qs if q["question"] not in qvec]
    if missing:
        print(f"[qvec] 补充计算 {len(missing)} 条问题向量", flush=True)
        vecs = embed_batch(missing, key, base, EMBED_MODEL)
        for q_text, vec in zip(missing, vecs):
            v = np.asarray(vec, dtype="float32")
            qvec[q_text] = v / (np.linalg.norm(v) or 1e-9)
    else:
        print(f"[qvec] 全部 60 题复用 {QVEC_PATH.name}", flush=True)
    return qvec


# --------------------------------------------------------------------------- #
# 方案 A：结构父子流
# --------------------------------------------------------------------------- #
def build_plan_a_layers(chunks: list[dict]) -> tuple[list[dict], list[dict], list[int], list[dict]]:
    """构造 L0 / L1 / L2 及 Plan A BM25（1,200–1,500 字）文档。"""
    by_art: dict[str, list[tuple[int, dict]]] = defaultdict(list)
    for idx, c in enumerate(chunks):
        by_art[c["article_id"]].append((idx, c))
    for v in by_art.values():
        v.sort(key=lambda t: t[1]["seq"])

    l1_list: list[dict] = []
    l0_to_l1 = [0] * len(chunks)
    l2_list: list[dict] = []
    bm25_docs: list[dict] = []

    for aid, items in by_art.items():
        # 1) L1：同一最深 path 下按 seq 连续拼接，正文上限 1,500 字；表格块独立保留单块
        runs: list[tuple[str, bool, list[tuple[int, dict]]]] = []
        for idx, c in items:
            is_tbl = c["kind"].startswith("table")
            if is_tbl:
                runs.append((c["path"], True, [(idx, c)]))
            elif runs and (not runs[-1][1]) and runs[-1][0] == c["path"]:
                runs[-1][2].append((idx, c))
            else:
                runs.append((c["path"], False, [(idx, c)]))

        for path, is_tbl, grp in runs:
            pieces: list[list[tuple[int, dict]]] = []
            if is_tbl:
                pieces = [grp]
            else:
                cur: list[tuple[int, dict]] = []
                cur_len = 0
                for idx, c in grp:
                    b_len = len(c["body"])
                    add_len = b_len if not cur else (cur_len + 1 + b_len)
                    if cur and add_len > 1500:
                        pieces.append(cur)
                        cur = [(idx, c)]
                        cur_len = b_len
                    else:
                        cur.append((idx, c))
                        cur_len = add_len
                if cur:
                    pieces.append(cur)

            n_parts = len(pieces)
            for k_idx, piece in enumerate(pieces, 1):
                l1_id = len(l1_list)
                joined_body = "\n".join(c["body"] for _, c in piece)
                text = f"[{path}] ({k_idx}/{n_parts}) {joined_body}"
                seqs = [c["seq"] for _, c in piece]
                for idx, _ in piece:
                    l0_to_l1[idx] = l1_id
                l1_list.append(
                    {
                        "l1_id": l1_id,
                        "article_id": aid,
                        "path": path,
                        "is_table": is_tbl,
                        "start_seq": seqs[0],
                        "end_seq": seqs[-1],
                        "seqs": seqs,
                        "text": text,
                    }
                )

        # 2) L2：按前两级（篇名 > h2 或 篇导语 intro / whole / nohead）分组，每组只取第 1 片 (<=1500 字)
        l2_groups: dict[str, list[tuple[int, dict]]] = {}
        for idx, c in items:
            parts = c["path"].split(" > ")
            if c["kind"] in ("intro", "whole", "nohead") or len(parts) == 1:
                gkey = "__intro__"
            else:
                gkey = " > ".join(parts[:2])
            l2_groups.setdefault(gkey, []).append((idx, c))

        for gkey, grp in l2_groups.items():
            picked: list[tuple[int, dict]] = []
            cur_len = 0
            for idx, c in grp:
                b_len = len(c["body"])
                add_len = b_len if not picked else (cur_len + 1 + b_len)
                if picked and add_len > 1500:
                    break
                picked.append((idx, c))
                cur_len = add_len
            first_c = picked[0][1]
            l2_label = first_c["path"].split(" > ")[0] if gkey == "__intro__" else gkey
            body_parts = []
            prev_p = None
            for _, c in picked:
                if c["path"] != prev_p and c["path"] != l2_label:
                    body_parts.append(f"[{c['path'].split(' > ')[-1]}] {c['body']}")
                else:
                    body_parts.append(c["body"])
                prev_p = c["path"]
            joined_body = "\n".join(body_parts)[:1500]
            text = f"[{l2_label}] {joined_body}"
            cov_l1: list[int] = []
            seen_l1: set[int] = set()
            for idx, _ in picked:
                lid = l0_to_l1[idx]
                if lid not in seen_l1:
                    seen_l1.add(lid)
                    cov_l1.append(lid)
            l2_list.append(
                {
                    "l2_id": len(l2_list),
                    "article_id": aid,
                    "l2_key": gkey,
                    "covered_l1_ids": cov_l1,
                    "text": text,
                }
            )

        # 3) Plan A BM25 文档：按 seq 累积到 1,200–1,500 字（不跨文章，最深 path 贴一次前缀，表格原位保留表头）
        cur_chunks: list[dict] = []
        for _, c in items:
            cand = cur_chunks + [c]
            rendered = render_common_prefix(cand)
            if cur_chunks and len(rendered) > 1500:
                bm25_docs.append(
                    {
                        "article_id": aid,
                        "start_seq": cur_chunks[0]["seq"],
                        "end_seq": cur_chunks[-1]["seq"],
                        "seqs": [x["seq"] for x in cur_chunks],
                        "text": render_common_prefix(cur_chunks),
                    }
                )
                cur_chunks = [c]
            else:
                cur_chunks = cand
        if cur_chunks:
            bm25_docs.append(
                {
                    "article_id": aid,
                    "start_seq": cur_chunks[0]["seq"],
                    "end_seq": cur_chunks[-1]["seq"],
                    "seqs": [x["seq"] for x in cur_chunks],
                    "text": render_common_prefix(cur_chunks),
                }
            )

    art_with_l2 = {x["article_id"] for x in l2_list}
    assert len(art_with_l2) == len(by_art), f"L2 覆盖文章数不足: {len(art_with_l2)} != {len(by_art)}"
    return l1_list, l2_list, l0_to_l1, bm25_docs


def plan_a_dense_candidates(
    qv: np.ndarray,
    V0: np.ndarray,
    V1: np.ndarray,
    V2: np.ndarray,
    l0_to_l1: list[int],
    l2_list: list[dict],
    top_n_layer: int = 200,
    l0_floor: int = 40,
    out_k: int = 150,
    rrf_k: int = 60,
) -> list[int]:
    s0 = V0 @ qv
    s1 = V1 @ qv
    s2 = V2 @ qv

    idx0 = np.argpartition(-s0, top_n_layer)[:top_n_layer]
    idx0 = idx0[np.argsort(-s0[idx0], kind="stable")].tolist()

    idx1 = np.argpartition(-s1, top_n_layer)[:top_n_layer]
    idx1 = idx1[np.argsort(-s1[idx1], kind="stable")].tolist()

    idx2 = np.argpartition(-s2, top_n_layer)[:top_n_layer]
    idx2 = idx2[np.argsort(-s2[idx2], kind="stable")].tolist()

    r0_map: dict[int, int] = {}
    for rank, i0 in enumerate(idx0, 1):
        lid = l0_to_l1[i0]
        if lid not in r0_map:
            r0_map[lid] = rank

    r1_map: dict[int, int] = {int(i1): rank for rank, i1 in enumerate(idx1, 1)}

    r2_map: dict[int, int] = {}
    for rank, i2 in enumerate(idx2, 1):
        for lid in l2_list[int(i2)]["covered_l1_ids"]:
            if lid not in r2_map:
                r2_map[lid] = rank

    all_l1 = set(r0_map) | set(r1_map) | set(r2_map)
    rrf_scores: dict[int, float] = {}
    for lid in all_l1:
        sc = 0.0
        if lid in r0_map:
            sc += 1.0 / (rrf_k + r0_map[lid])
        if lid in r1_map:
            sc += 1.0 / (rrf_k + r1_map[lid])
        if lid in r2_map:
            sc += 1.0 / (rrf_k + r2_map[lid])
        rrf_scores[lid] = sc

    # L0 Top-40 保底映射 L1 进池
    floor_l1s: list[int] = []
    seen_floor: set[int] = set()
    for i0 in idx0[:l0_floor]:
        lid = l0_to_l1[i0]
        if lid not in seen_floor:
            seen_floor.add(lid)
            floor_l1s.append(lid)

    pool: list[int] = list(floor_l1s)
    ranked_all = sorted(all_l1, key=lambda lid: (-rrf_scores[lid], lid))
    for lid in ranked_all:
        if len(pool) >= out_k:
            break
        if lid not in seen_floor:
            seen_floor.add(lid)
            pool.append(lid)

    pool.sort(key=lambda lid: (-rrf_scores[lid], lid))
    return pool[:out_k]


# --------------------------------------------------------------------------- #
# 方案 B：优化滑窗流
# --------------------------------------------------------------------------- #
def _h2_key(c: dict) -> str:
    parts = c["path"].split(" > ")
    if c["kind"] in ("intro", "whole", "nohead") or len(parts) == 1:
        return "__root__"
    return parts[1]


def build_plan_b_windows_and_bm25(
    chunks: list[dict],
) -> tuple[list[dict], list[dict], dict[tuple[str, int], dict]]:
    """构造方案 B 的动态预算滑窗（step=2, 600–900 字, 上限 1200, 表格隔离）与 BM25（600–800 字）。"""
    by_art: dict[str, list[dict]] = defaultdict(list)
    chunk_lookup: dict[tuple[str, int], dict] = {}
    for c in chunks:
        by_art[c["article_id"]].append(c)
        chunk_lookup[(c["article_id"], c["seq"])] = c
    for v in by_art.values():
        v.sort(key=lambda c: c["seq"])

    windows: list[dict] = []
    bm25_docs: list[dict] = []

    for aid, items in by_art.items():
        # 按 H2（含 intro/whole 与首个 H2 的边界）与表格边界切出连续正文段
        prose_runs: list[tuple[str, list[dict]]] = []
        for c in items:
            h2 = _h2_key(c)
            if c["kind"].startswith("table"):
                # 表格块独立成窗，不混入普通正文窗口
                windows.append(
                    {
                        "win_id": len(windows),
                        "article_id": aid,
                        "h2_key": h2,
                        "is_table": True,
                        "seqs": [c["seq"]],
                        "start_seq": c["seq"],
                        "end_seq": c["seq"],
                        "text": c["text"],
                    }
                )
                bm25_docs.append(
                    {
                        "article_id": aid,
                        "h2_key": h2,
                        "is_table": True,
                        "seqs": [c["seq"]],
                        "start_seq": c["seq"],
                        "end_seq": c["seq"],
                        "text": c["text"],
                    }
                )
                # 用哨兵隔开表格前后的普通正文，避免跨表格直接拼成连续段
                if prose_runs and prose_runs[-1][1]:
                    prose_runs.append((h2, []))
            else:
                if prose_runs and prose_runs[-1][0] == h2 and prose_runs[-1][1]:
                    prose_runs[-1][1].append(c)
                elif prose_runs and not prose_runs[-1][1]:
                    prose_runs[-1] = (h2, [c])
                else:
                    prose_runs.append((h2, [c]))

        for h2, run in prose_runs:
            if not run:
                continue
            # 1) 滑窗 step = 2, 目标 600-900, 硬上限 1200
            seen_spans: set[tuple[int, ...]] = set()
            m = len(run)
            for s in range(0, m, 2):
                e = s
                cur: list[dict] = []
                while e < m:
                    cand = cur + [run[e]]
                    txt = render_common_prefix(cand)
                    if cur and len(txt) > 1200:
                        break
                    cur = cand
                    e += 1
                    if len(txt) >= 600:
                        # 若落在 600-900 区间直接停；若刚跨过 900（但在 1200 内）也停
                        break
                # 尾部若不足 600 且前面还有同段块，尝试向前回溯补齐到 600-900（不超 900/1200）
                s_idx = s
                while len(render_common_prefix(cur)) < 600 and s_idx > 0:
                    prev_cand = [run[s_idx - 1]] + cur
                    prev_txt = render_common_prefix(prev_cand)
                    if len(prev_txt) > 900 and len(render_common_prefix(cur)) >= 400:
                        break
                    if len(prev_txt) > 1200:
                        break
                    cur = prev_cand
                    s_idx -= 1

                span_key = tuple(c["seq"] for c in cur)
                if span_key in seen_spans:
                    continue
                seen_spans.add(span_key)
                windows.append(
                    {
                        "win_id": len(windows),
                        "article_id": aid,
                        "h2_key": h2,
                        "is_table": False,
                        "seqs": list(span_key),
                        "start_seq": span_key[0],
                        "end_seq": span_key[-1],
                        "text": render_common_prefix(cur),
                    }
                )

            # 2) Plan B BM25：同段按最深 path 贴一次前缀，累积到 600–800 字
            cur_bm: list[dict] = []
            for c in run:
                cand = cur_bm + [c]
                txt = render_common_prefix(cand)
                if cur_bm and len(txt) > 800:
                    bm25_docs.append(
                        {
                            "article_id": aid,
                            "h2_key": h2,
                            "is_table": False,
                            "seqs": [x["seq"] for x in cur_bm],
                            "start_seq": cur_bm[0]["seq"],
                            "end_seq": cur_bm[-1]["seq"],
                            "text": render_common_prefix(cur_bm),
                        }
                    )
                    cur_bm = [c]
                else:
                    cur_bm = cand
            if cur_bm:
                bm25_docs.append(
                    {
                        "article_id": aid,
                        "h2_key": h2,
                        "is_table": False,
                        "seqs": [x["seq"] for x in cur_bm],
                        "start_seq": cur_bm[0]["seq"],
                        "end_seq": cur_bm[-1]["seq"],
                        "text": render_common_prefix(cur_bm),
                    }
                )

    return windows, bm25_docs, chunk_lookup


# --------------------------------------------------------------------------- #
# Rerank 缓存与后处理组装
# --------------------------------------------------------------------------- #
def run_rerank_with_cache(
    queries: list[dict],
    candidates_per_q: dict[str, list[str]],
    cache_path: Path,
    key: str,
    base: str,
    workers: int = 6,
) -> dict[str, list[float]]:
    scores_map: dict[str, list[float]] = {}
    if cache_path.exists():
        for l in cache_path.open(encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                qid = r["qid"]
                if len(r["scores"]) == len(candidates_per_q.get(qid, [])):
                    scores_map[qid] = r["scores"]

    todo = [q for q in queries if q["qid"] not in scores_map]
    print(f"[rerank] {cache_path.name}: 已有 {len(scores_map)}/60 | 待跑 {len(todo)}", flush=True)
    if todo:
        t0 = time.time()
        lock = threading.Lock()
        done_cnt = [0]

        def work(q: dict) -> tuple[str, list[float]]:
            qid = q["qid"]
            docs = candidates_per_q[qid]
            sc = rerank_docs(q["question"], docs, key, base)
            return qid, sc

        with cache_path.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(work, q): q["qid"] for q in todo}
            for fu in as_completed(futs):
                qid, sc = fu.result()
                scores_map[qid] = sc
                with lock:
                    fh.write(json.dumps({"qid": qid, "scores": sc}, ensure_ascii=False) + "\n")
                    fh.flush()
                    done_cnt[0] += 1
                    if done_cnt[0] % 10 == 0 or done_cnt[0] == len(todo):
                        print(f"  [{cache_path.name}] {done_cnt[0]}/{len(todo)} ({time.time()-t0:.1f}s)", flush=True)

    return scores_map


def assemble_plan_a(cands: list[dict], scores: list[float], k_max: int = 10, min_keep: int = 3) -> list[dict]:
    if not cands:
        return []
    order = sorted(range(len(cands)), key=lambda i: -scores[i])
    top1 = scores[order[0]]
    thresh = max(0.05, top1 * 0.25)

    picked: list[dict] = []
    art_cnt: dict[str, int] = defaultdict(int)
    art_first_rank: dict[str, int] = {}

    for rank_idx, idx in enumerate(order):
        sc = scores[idx]
        if len(picked) >= k_max:
            break
        if len(picked) >= min_keep and sc < thresh:
            break
        c = cands[idx]
        aid = c["article_id"]
        if art_cnt[aid] >= 2:
            continue
        art_cnt[aid] += 1
        art_first_rank.setdefault(aid, rank_idx)
        picked.append(
            {
                "article_id": aid,
                "start_seq": c["start_seq"],
                "end_seq": c["end_seq"],
                "score": round(float(sc), 6),
                "text": c["text"],
            }
        )

    # 同篇文章按原文 seq 升序邻近排列
    picked.sort(key=lambda x: (art_first_rank[x["article_id"]], x["start_seq"], x["end_seq"]))
    return picked


def assemble_plan_b(
    cands: list[dict],
    scores: list[float],
    chunk_lookup: dict[tuple[str, int], dict],
    k_max: int = 10,
    min_keep: int = 3,
) -> list[dict]:
    if not cands:
        return []
    order = sorted(range(len(cands)), key=lambda i: -scores[i])
    top1 = scores[order[0]]
    thresh = max(0.05, top1 * 0.25)

    segments: list[dict] = []
    art_cnt: dict[str, int] = defaultdict(int)
    art_first_rank: dict[str, int] = {}

    for rank_idx, idx in enumerate(order):
        sc = scores[idx]
        c = cands[idx]
        aid = c["article_id"]
        h2 = c["h2_key"]
        is_tbl = c["is_table"]
        seqs = set(c["seqs"])

        if len(segments) >= min_keep and sc < thresh:
            break

        # 尝试合并同一 H2 内相邻或重叠的非表格窗口（不重复拼接重叠块）
        merged_into = None
        if not is_tbl:
            c_min, c_max = min(seqs), max(seqs)
            for seg in segments:
                if seg["article_id"] == aid and (not seg["is_table"]) and seg["h2_key"] == h2:
                    s_min, s_max = min(seg["seqs"]), max(seg["seqs"])
                    if c_min <= s_max + 1 and s_min <= c_max + 1:
                        seg["seqs"] |= seqs
                        seg["score"] = max(seg["score"], float(sc))
                        merged_into = seg
                        break

        if merged_into is not None:
            # 若桥接了另一个同 H2 段，顺便吸收链式重叠
            i = 0
            while i < len(segments):
                other = segments[i]
                if (
                    other is not merged_into
                    and other["article_id"] == aid
                    and (not other["is_table"])
                    and other["h2_key"] == h2
                ):
                    m_min, m_max = min(merged_into["seqs"]), max(merged_into["seqs"])
                    o_min, o_max = min(other["seqs"]), max(other["seqs"])
                    if m_min <= o_max + 1 and o_min <= m_max + 1:
                        merged_into["seqs"] |= other["seqs"]
                        merged_into["score"] = max(merged_into["score"], other["score"])
                        segments.pop(i)
                        art_cnt[aid] -= 1
                        continue
                i += 1
            continue

        if len(segments) >= k_max:
            continue
        if art_cnt[aid] >= 2:
            continue

        art_cnt[aid] += 1
        art_first_rank.setdefault(aid, rank_idx)
        segments.append(
            {
                "article_id": aid,
                "h2_key": h2,
                "is_table": is_tbl,
                "seqs": set(seqs),
                "score": float(sc),
                "raw_text": c["text"],
            }
        )

    out: list[dict] = []
    for seg in segments:
        aid = seg["article_id"]
        sorted_seqs = sorted(seg["seqs"])
        if seg["is_table"]:
            txt = seg["raw_text"]
        else:
            txt = render_common_prefix([chunk_lookup[(aid, s)] for s in sorted_seqs])
        out.append(
            {
                "article_id": aid,
                "start_seq": sorted_seqs[0],
                "end_seq": sorted_seqs[-1],
                "score": round(seg["score"], 6),
                "text": txt,
            }
        )

    # 同篇按序邻近拼接
    out.sort(key=lambda x: (art_first_rank[x["article_id"]], x["start_seq"], x["end_seq"]))
    return out


# --------------------------------------------------------------------------- #
# 离线指标统计
# --------------------------------------------------------------------------- #
def evaluate_ctx_rows(rows: list[dict], qs: list[dict]) -> dict:
    qmap = {q["qid"]: q for q in qs}
    hits = all_hits = recalls = segs = chars = uniq_arts = 0.0
    n = len(rows)
    for r in rows:
        gold = qmap[r["qid"]]["article_ids"]
        items = r["items"]
        ret_ids = [x["article_id"] for x in items]
        hits += 1.0 if (set(ret_ids) & set(gold)) else 0.0
        all_hits += retrieval_hit(ret_ids, gold)
        recalls += retrieval_recall(ret_ids, gold)
        segs += len(items)
        chars += sum(len(x["text"]) for x in items)
        uniq_arts += len(set(ret_ids))
    return {
        "n": n,
        "hit@10": round(hits / n, 4),
        "all_hit@10": round(all_hits / n, 4),
        "retrieval_recall": round(recalls / n, 4),
        "avg_segments": round(segs / n, 2),
        "avg_chars": round(chars / n, 1),
        "avg_unique_articles": round(uniq_arts / n, 2),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--rerank-workers", type=int, default=6)
    ap.add_argument("--skip-api-test", action="store_true")
    args = ap.parse_args()

    sf_key, sf_base = load_sf_config()
    if not args.skip_api_test:
        test_sf_connectivity(sf_key, sf_base)

    qs = load_probe60()
    qexp = prepare_qexp(qs)
    qvec = load_query_vectors(qs, sf_key, sf_base)

    chunks = [json.loads(l) for l in V3_CHUNKS_PATH.open(encoding="utf-8") if l.strip()]
    print(f"[corpus] 加载 v3 chunks: {len(chunks)} 条", flush=True)

    # ======================================================================= #
    # 方案 A：结构父子流
    # ======================================================================= #
    print("\n=== 构建方案 A（结构父子流） ===", flush=True)
    l1_list, l2_list, l0_to_l1, bm25_a_docs = build_plan_a_layers(chunks)
    bm25_a_lens = [len(d["text"]) for d in bm25_a_docs]
    print(
        f"[A] L0={len(chunks)} | L1={len(l1_list)} (mean={np.mean([len(x['text']) for x in l1_list]):.0f}) | "
        f"L2={len(l2_list)} (mean={np.mean([len(x['text']) for x in l2_list]):.0f}) | "
        f"BM25={len(bm25_a_docs)} (mean={np.mean(bm25_a_lens):.0f}, p50={np.median(bm25_a_lens):.0f})",
        flush=True,
    )

    with (CACHE / "v3_A_l1.jsonl").open("w", encoding="utf-8") as fh:
        for r in l1_list:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    with (CACHE / "v3_A_l2.jsonl").open("w", encoding="utf-8") as fh:
        for r in l2_list:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    V0 = build_or_load_embeddings(
        [c["text"] for c in chunks], CACHE / "emb_v3_A_l0", sf_key, sf_base, args.batch, args.workers
    )
    V1 = build_or_load_embeddings(
        [r["text"] for r in l1_list], CACHE / "emb_v3_A_l1", sf_key, sf_base, args.batch, args.workers
    )
    V2 = build_or_load_embeddings(
        [r["text"] for r in l2_list], CACHE / "emb_v3_A_l2", sf_key, sf_base, args.batch, args.workers
    )

    bm_a = ChunkBM25([d["text"] for d in bm25_a_docs])
    cands_a: dict[str, list[dict]] = {}
    docs_a_for_rerank: dict[str, list[str]] = {}
    for q in qs:
        qid = q["qid"]
        qv = qvec[q["question"]]
        dense_l1_ids = plan_a_dense_candidates(qv, V0, V1, V2, l0_to_l1, l2_list, 200, 40, 150, 60)
        bm_ids = bm_a.topk(qexp[qid]["expanded"], k=150)

        union_cands: list[dict] = []
        seen_txt: set[str] = set()
        for lid in dense_l1_ids:
            r = l1_list[lid]
            if r["text"] not in seen_txt:
                seen_txt.add(r["text"])
                union_cands.append(r)
        for bid in bm_ids:
            r = bm25_a_docs[bid]
            if r["text"] not in seen_txt:
                seen_txt.add(r["text"])
                union_cands.append(r)

        cands_a[qid] = union_cands[:300]
        docs_a_for_rerank[qid] = [x["text"] for x in cands_a[qid]]

    print(
        f"[A] 候选池平均大小: {np.mean([len(v) for v in cands_a.values()]):.1f} "
        f"(min={min(len(v) for v in cands_a.values())}, max={max(len(v) for v in cands_a.values())})",
        flush=True,
    )
    scores_a = run_rerank_with_cache(
        qs, docs_a_for_rerank, CACHE / "rerank_v3_A_p60.jsonl", sf_key, sf_base, args.rerank_workers
    )

    ctx_a_rows: list[dict] = []
    for q in qs:
        qid = q["qid"]
        items = assemble_plan_a(cands_a[qid], scores_a[qid], k_max=10, min_keep=3)
        ctx_a_rows.append(
            {
                "qid": qid,
                "items": [{"article_id": x["article_id"], "text": x["text"], "seq_range": [x["start_seq"], x["end_seq"]], "score": x["score"]} for x in items],
                "contexts": [x["text"] for x in items],
            }
        )
    ctx_a_path = CACHE / "ctx_ab_v3_A_p60.jsonl"
    with ctx_a_path.open("w", encoding="utf-8") as fh:
        for r in ctx_a_rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    # ======================================================================= #
    # 方案 B：优化滑窗流
    # ======================================================================= #
    print("\n=== 构建方案 B（优化滑窗流） ===", flush=True)
    b_windows, bm25_b_docs, chunk_lookup = build_plan_b_windows_and_bm25(chunks)
    win_lens = [len(w["text"]) for w in b_windows]
    bm_b_lens = [len(d["text"]) for d in bm25_b_docs]
    print(
        f"[B] Windows={len(b_windows)} (mean={np.mean(win_lens):.0f}, p50={np.median(win_lens):.0f}, max={max(win_lens)}) | "
        f"BM25={len(bm25_b_docs)} (mean={np.mean(bm_b_lens):.0f}, p50={np.median(bm_b_lens):.0f})",
        flush=True,
    )

    with (CACHE / "v3_B_win.jsonl").open("w", encoding="utf-8") as fh:
        for w in b_windows:
            fh.write(json.dumps(w, ensure_ascii=False) + "\n")

    VB = build_or_load_embeddings(
        [w["text"] for w in b_windows], CACHE / "emb_v3_B_win", sf_key, sf_base, args.batch, args.workers
    )
    bm_b = ChunkBM25([d["text"] for d in bm25_b_docs])

    cands_b: dict[str, list[dict]] = {}
    docs_b_for_rerank: dict[str, list[str]] = {}
    for q in qs:
        qid = q["qid"]
        qv = qvec[q["question"]]
        sb = VB @ qv
        top_w = np.argpartition(-sb, 150)[:150]
        top_w = top_w[np.argsort(-sb[top_w], kind="stable")].tolist()
        bm_ids = bm_b.topk(qexp[qid]["expanded"], k=150)

        union_cands: list[dict] = []
        seen_txt: set[str] = set()
        for wid in top_w:
            r = b_windows[int(wid)]
            if r["text"] not in seen_txt:
                seen_txt.add(r["text"])
                union_cands.append(r)
        for bid in bm_ids:
            r = bm25_b_docs[bid]
            if r["text"] not in seen_txt:
                seen_txt.add(r["text"])
                union_cands.append(r)

        cands_b[qid] = union_cands[:300]
        docs_b_for_rerank[qid] = [x["text"] for x in cands_b[qid]]

    print(
        f"[B] 候选池平均大小: {np.mean([len(v) for v in cands_b.values()]):.1f} "
        f"(min={min(len(v) for v in cands_b.values())}, max={max(len(v) for v in cands_b.values())})",
        flush=True,
    )
    scores_b = run_rerank_with_cache(
        qs, docs_b_for_rerank, CACHE / "rerank_v3_B_p60.jsonl", sf_key, sf_base, args.rerank_workers
    )

    ctx_b_rows: list[dict] = []
    for q in qs:
        qid = q["qid"]
        items = assemble_plan_b(cands_b[qid], scores_b[qid], chunk_lookup, k_max=10, min_keep=3)
        ctx_b_rows.append(
            {
                "qid": qid,
                "items": [{"article_id": x["article_id"], "text": x["text"], "seq_range": [x["start_seq"], x["end_seq"]], "score": x["score"]} for x in items],
                "contexts": [x["text"] for x in items],
            }
        )
    ctx_b_path = CACHE / "ctx_ab_v3_B_p60.jsonl"
    with ctx_b_path.open("w", encoding="utf-8") as fh:
        for r in ctx_b_rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    # ======================================================================= #
    # 离线指标汇总
    # ======================================================================= #
    metrics_a = evaluate_ctx_rows(ctx_a_rows, qs)
    metrics_b = evaluate_ctx_rows(ctx_b_rows, qs)
    summary = {
        "probe": "probe60",
        "chunks_source": str(V3_CHUNKS_PATH.name),
        "plan_A": {
            "ctx_path": str(ctx_a_path),
            "counts": {"l0": len(chunks), "l1": len(l1_list), "l2": len(l2_list), "bm25": len(bm25_a_docs)},
            "metrics": metrics_a,
        },
        "plan_B": {
            "ctx_path": str(ctx_b_path),
            "counts": {"windows": len(b_windows), "bm25": len(bm25_b_docs)},
            "metrics": metrics_b,
        },
    }
    metrics_path = CACHE / "ab_v3_metrics_p60.json"
    metrics_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== probe60 离线评测汇总 ===", flush=True)
    for name, m in [("Plan A (结构父子流)", metrics_a), ("Plan B (优化滑窗流)", metrics_b)]:
        print(
            f"{name}: hit@10={m['hit@10']:.4f} | all_hit@10={m['all_hit@10']:.4f} | "
            f"retrieval_recall={m['retrieval_recall']:.4f} | avg_segments={m['avg_segments']:.2f} | "
            f"avg_chars={m['avg_chars']:.1f} | avg_unique_articles={m['avg_unique_articles']:.2f}",
            flush=True,
        )
    print(f"→ {ctx_a_path}\n→ {ctx_b_path}\n→ {metrics_path}", flush=True)


if __name__ == "__main__":
    main()
