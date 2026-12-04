"""v4 离线上下文构建：规范父片 + 整篇 BM25 + 非对称 RRF + Rank-Union Floor + Qwen3-Reranker-8B。

对应 docs/13_industrial_rag_reassessment.md 第七节「第一档：主线冻结方案」。
核心修复：
1. 规范父片（600–1,500 字）：修 L2 超 1,500 字直接 break 的截断盲区；L1 不再遇短 H4 即停。
2. 所有候选统一到父片，按 (article_id, seq_range) 区间去重，消除同文重叠段。
3. 整篇 BM25（bm25_article_split.pkl）+ 父片 BM25 + L0/父片/骨架向量做非对称 RRF，
   Dense Top-15 / BM25 Top-15 无条件直通，凑 100 唯一候选送 Qwen3-Reranker-8B。
4. 0 Token 接入 glossary（产品线防误判）与 doctype（条件回扩）。
5. 表头与正文解耦、[Doc i] 显式分隔、max_total_chars=8,500 硬封顶。

产物：
- data/cache/v4_slices.jsonl             规范父片元数据
- data/cache/emb_v4_slice.{f32,meta.json}
- data/cache/emb_v4_skel.{f32,meta.json}
- data/cache/rerank_v4_p60.jsonl         Qwen3-Reranker-8B 原始打分
- data/cache/ctx_v4_p60.jsonl            兼容 run_agent13.py --ctx-file
- data/cache/v4_metrics_p60.json         离线指标与逐题装配诊断

用法：
    python src/build_v4_ctx.py --stage slices     # 只建父片，看分布
    python src/build_v4_ctx.py                    # 全量构建 + 离线指标
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import threading
import time
from collections import Counter, defaultdict, OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from bm25_index import ArticleBM25, tokenize_split  # noqa: E402
from build_ab_v3_ctx import (  # noqa: E402
    CACHE,
    RAW,
    ChunkBM25,
    build_or_load_embeddings,
    load_probe60,
    load_query_vectors,
    load_sf_config,
    prepare_qexp,
    rerank_docs,
    test_sf_connectivity,
)
from metrics import retrieval_hit, retrieval_recall  # noqa: E402

V3_CHUNKS_PATH = CACHE / "chunks_struct_v3_t300.jsonl"
KB_PATH = RAW / "wix_kb_corpus.jsonl"
DOCTYPE_PATH = CACHE / "doctype_deepseek.jsonl"
GLOSSARY_TYPED = ROOT / "data" / "glossary" / "typed.jsonl"
TERMS16_PATH = CACHE / "exp_terms_deepseek_v41.jsonl"
TERMS17_PATH = ROOT / "runs" / "17_subagent_terms" / "terms.jsonl"

SLICES_PATH = CACHE / "v4_slices.jsonl"
RERANK_CACHE = CACHE / "rerank_v4_p60.jsonl"
CTX_PATH = CACHE / "ctx_v4_p60.jsonl"
METRICS_PATH = CACHE / "v4_metrics_p60.json"

MAX_TOTAL_CHARS = 8500
RRF_K = 60
RERANK_BATCH = 25

# 各通道 RRF 权重：向量原句三路 + 词法补词两路；整篇 BM25 是 17 轮验证过的主力。
CHANNEL_W = {
    "dense_slice": 1.00,
    "dense_l0": 0.55,
    "dense_skel": 0.40,
    "bm25_article": 1.00,
    "bm25_slice": 0.75,
}
DENSE_CHANNELS = {"dense_slice", "dense_l0", "dense_skel"}
BM25_CHANNELS = {"bm25_article", "bm25_slice"}


# --------------------------------------------------------------------------- #
# 基础加载
# --------------------------------------------------------------------------- #
def load_kb_meta() -> dict[str, dict]:
    out: dict[str, dict] = {}
    with KB_PATH.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            out[str(r["id"])] = {
                "title": (r.get("title") or "").strip(),
                "contents": (r.get("contents") or "").strip(),
                "article_type": (r.get("article_type") or "article").strip(),
                "url": r.get("url", ""),
            }
    return out


def load_doctype() -> dict[str, str]:
    out: dict[str, str] = {}
    if DOCTYPE_PATH.exists():
        with DOCTYPE_PATH.open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    r = json.loads(line)
                    out[r["article_id"]] = r.get("label", "")
    return out


NOISE_PRODUCT_LINES = {
    "wix app", "wix site", "wix account", "cms", "accessibility", "troubleshooting",
    "domain status", "product page", "workflows", "third-party app", "apps made by wix",
    "wix studio faqs", "desktop pos solutions", "wix channels", "wix media", "site performance",
    "seo setup checklist", "social media marketing", "wix referrals", "wix referral program",
}
GENERIC_TERMS = {
    "wix", "wix wix", "about", "learn more", "click here", "read more", "sign up",
    "log in", "dashboard", "settings", "site", "page", "editor", "premium plan",
}


def load_glossary() -> dict:
    """清洗 typed.jsonl：产品线用于防误判，核心词用于 0 Token 补词。"""
    rows = []
    with GLOSSARY_TYPED.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))

    product_lines = []
    terms = []
    third_party = []
    for r in rows:
        canon = (r.get("canonical") or "").strip()
        low = canon.lower()
        if not canon or low in GENERIC_TERMS:
            continue
        aliases = [a.strip() for a in (r.get("aliases") or []) if a and a.strip()]
        bad = any(("wix wix" in a.lower() or a.lower().startswith("about ")) for a in [canon, *aliases])
        if bad:
            continue
        rec = {
            "canonical": canon,
            "aliases": aliases,
            "type": r.get("type"),
            "tier": r.get("tier"),
            "df": int(r.get("df") or 0),
            "title_df": int(r.get("title_df") or 0),
        }
        if r.get("type") == "product_line" and low not in NOISE_PRODUCT_LINES:
            product_lines.append(rec)
        elif r.get("type") == "third_party":
            third_party.append(rec)
        elif r.get("type") in ("term", "feature") and r.get("tier") in ("core", "extended"):
            if len(canon) >= 3:
                terms.append(rec)

    product_lines.sort(key=lambda x: -len(x["canonical"]))
    terms.sort(key=lambda x: (-x["title_df"], -x["df"], x["canonical"]))
    terms = terms[:160]
    return {
        "product_lines": product_lines,
        "terms": terms,
        "third_party": third_party,
    }


def _alias_pattern(alias: str) -> re.Pattern:
    return re.compile(r"(?<![a-z0-9])" + re.escape(alias.lower()) + r"(?![a-z0-9])")


def match_glossary(text: str, entries: list[dict]) -> list[dict]:
    low = (text or "").lower()
    hits = []
    for e in entries:
        names = [e["canonical"], *e.get("aliases", [])]
        if any(len(n) >= 3 and _alias_pattern(n).search(low) for n in names):
            hits.append(e)
    return hits


def product_lines_in(text: str, glossary: dict) -> set[str]:
    return {e["canonical"] for e in match_glossary(text, glossary["product_lines"])}


def best_product_line(text: str, glossary: dict) -> str | None:
    """标题里可能同时出现 Wix Stores 与 Wix Stores POS，取最长别名命中。"""
    low = (text or "").lower()
    best = None
    best_len = 0
    for e in glossary["product_lines"]:
        for n in [e["canonical"], *e.get("aliases", [])]:
            if len(n) < 3:
                continue
            if _alias_pattern(n).search(low) and len(n) > best_len:
                best, best_len = e["canonical"], len(n)
    return best


# --------------------------------------------------------------------------- #
# 规范父片（Normalized Parent Slices）
# --------------------------------------------------------------------------- #
def h2_key(c: dict) -> str:
    parts = c["path"].split(" > ")
    if c["kind"] in ("intro", "whole", "nohead") or len(parts) == 1:
        return "__root__"
    return parts[1]


def render_body(chunks: list[dict], h2_label: str) -> str:
    """正文里只在 H4 变化处贴一次短标题；不贴全 path，省 854 字/题的表头噪音。"""
    parts: list[str] = []
    prev_label: str | None = None
    for c in chunks:
        if c["kind"] in ("h4", "h3"):
            label = c["path"].split(" > ")[-1]
            if label != prev_label and label != h2_label:
                parts.append(f"[{label}]")
                prev_label = label
        parts.append(c["body"])
    return "\n".join(parts).strip()


def unit_len(chunks: list[dict]) -> int:
    """渲染长度近似：正文 + 换行 + H4 短标题（render_body 只贴一次）。"""
    n = sum(len(c["body"]) + 1 for c in chunks)
    if chunks and chunks[0]["kind"] in ("h4", "h3"):
        n += len(chunks[0]["path"].split(" > ")[-1]) + 3
    return n


def is_independent_h4(chunks: list[dict]) -> bool:
    label = chunks[0]["path"].split(" > ")[-1]
    low = label.lower()
    sec_len = int(chunks[0].get("section_len") or unit_len(chunks))
    if "faq" in low or "frequently asked" in low:
        return True
    if "template" in low:
        return True
    if re.search(r"\b(us|usa|uk|canada|australia|germany|france|italy|spain|japan|brazil|mexico|india)\b", low):
        return True
    # 独立问句型 H4：FAQ 节里每个问题各自成片
    if low.rstrip().endswith("?") or re.match(
        r"^(what|how|can|do|does|is|are|why|where|when|which|should|will|may|who)\b", low
    ):
        return True
    return sec_len >= 450


def split_by_l0(
    chunks: list[dict],
    target_min: int = 1000,
    target_max: int = 1400,
    hard: int = 1500,
) -> list[list[dict]]:
    """条件 B：只在 L0 叶子边界切，1,000–1,400 字，硬上限 1,500。"""
    if not chunks:
        return []
    out: list[list[dict]] = []
    cur: list[dict] = []
    cur_len = 0
    for c in chunks:
        bl = len(c["body"]) + 1
        if cur and (cur_len + bl > hard or cur_len >= target_min):
            out.append(cur)
            cur, cur_len = [], 0
        cur.append(c)
        cur_len += bl
    if cur:
        out.append(cur)

    # 尾片 <350 字：与前片合并后按 L0 边界对半均分，防碎尾
    if len(out) >= 2 and unit_len(out[-1]) < 350:
        merged = out[-2] + out[-1]
        total = unit_len(merged)
        half = total / 2.0
        a: list[dict] = []
        b: list[dict] = []
        acc = 0
        for c in merged:
            if acc < half:
                a.append(c)
                acc += len(c["body"]) + 1
            else:
                b.append(c)
        if a and b:
            out = out[:-2] + [a, b]
        else:
            out = out[:-2] + [merged]
    return out


def split_table_run(run: list[dict]) -> list[list[dict]]:
    """条件 C：表格前后强制隔离；连续同表头的表格行合并，单表超 1,500 字按行切并复制表头。"""
    groups: list[list[dict]] = []
    cur: list[dict] = []
    cur_len = 0
    header = None
    for c in run:
        body = c["body"]
        h = body.split("\n", 1)[0] if body else ""
        bl = len(body) + 1
        if bl > 1500:
            if cur:
                groups.append(cur)
                cur, cur_len, header = [], 0, None
            lines = body.split("\n")
            head = lines[0]
            buf = [head]
            used = len(head) + 1
            for row in lines[1:]:
                if used + len(row) + 1 > 1450 and len(buf) > 1:
                    groups.append([{**c, "body": "\n".join(buf)}])
                    buf = [head, row]
                    used = len(head) + len(row) + 2
                else:
                    buf.append(row)
                    used += len(row) + 1
            if len(buf) > 1:
                groups.append([{**c, "body": "\n".join(buf)}])
            continue
        if cur and (h != header or cur_len + bl > 1500):
            groups.append(cur)
            cur, cur_len, header = [], 0, None
        cur.append(c)
        cur_len += bl
        header = h
    if cur:
        groups.append(cur)
    return groups


def render_article_flat(items: list[dict], title: str) -> str:
    """整篇短文合并渲染：按 seq 升序保留 H2/H4 短标签，不切分。"""
    parts: list[str] = []
    prev_h2: str | None = None
    prev_h4: str | None = None
    for c in items:
        h2 = h2_key(c)
        if h2 != "__root__" and h2 != title and h2 != prev_h2:
            parts.append(f"[{h2}]")
            prev_h2 = h2
            prev_h4 = None
        if c["kind"] in ("h4", "h3"):
            label = c["path"].split(" > ")[-1]
            if label != prev_h4 and label != h2 and label != title:
                parts.append(f"[{label}]")
                prev_h4 = label
        parts.append(c["body"])
    return "\n".join(parts).strip()


def build_article_slices(
    aid: str,
    items: list[dict],
    title: str,
    doctype: str,
    article_type: str,
    short_article_max: int = 0,
    merge_root_intro: bool = False,
    full_body_len: int | None = None,
) -> tuple[list[dict], Counter]:
    """一篇 → 若干规范父片。返回 (slices, 条件计数)。"""
    sorted_items = sorted(items, key=lambda x: x["seq"])
    stat: Counter = Counter()

    # 规则 1：短文整篇豁免（正文总长 <= short_article_max 时整篇合并为 1 个规范父片）
    if short_article_max > 0:
        eff_len = full_body_len if full_body_len is not None else sum(len(c["body"]) + 1 for c in sorted_items)
        if eff_len <= short_article_max:
            flat_body = render_article_flat(sorted_items, title)
            seqs = [c["seq"] for c in sorted_items]
            is_tbl = all(c["kind"].startswith("table") for c in sorted_items)
            n_h2 = len({h2_key(c) for c in sorted_items})
            stat["short_exempt" if n_h2 > 1 else "small"] += 1
            sl = {
                "slice_id": 0,
                "article_id": aid,
                "title": title,
                "h2_key": "__root__",
                "h2_label": title,
                "path": title,
                "kind": "table" if is_tbl else "prose",
                "is_table": is_tbl,
                "start_seq": seqs[0],
                "end_seq": seqs[-1],
                "seqs": seqs,
                "body": flat_body,
                "text": f"[{title}] {flat_body}",
                "chars": len(flat_body),
                "prefix_chars": 0,
                "part_index": 0,
                "part_count": 1,
                "doctype": doctype,
                "article_type": article_type,
            }
            return [sl], stat

    groups: "OrderedDict[str, list[dict]]" = OrderedDict()
    for c in sorted_items:
        groups.setdefault(h2_key(c), []).append(c)

    slices: list[dict] = []

    for h2, group in groups.items():
        h2_label = title if h2 == "__root__" else h2
        total = len(render_body(group, h2_label))
        has_h4 = any(c["kind"] == "h4" for c in group)
        has_table = any(c["kind"].startswith("table") for c in group)
        if total > 1500:
            stat["A" if has_h4 else ("C" if has_table else "B")] += 1
        else:
            stat["small"] += 1

        # 按表格边界 + seq 断点切成 prose / table run；表格前后、跨组间隙必落刀
        runs: list[tuple[bool, list[dict]]] = []
        prev_seq = None
        for c in group:
            is_t = c["kind"].startswith("table")
            gap = prev_seq is not None and c["seq"] != prev_seq + 1
            if runs and runs[-1][0] == is_t and not gap:
                runs[-1][1].append(c)
            else:
                runs.append((is_t, [c]))
            prev_seq = c["seq"]

        for is_table, run in runs:
            if is_table:
                pieces = split_table_run(run)
            else:
                if len(render_body(run, h2_label)) <= 1500:
                    pieces = [run]
                else:
                    units: list[list] = []
                    for c in run:
                        if not units:
                            units.append([c["kind"], [c]])
                            continue
                        k, arr = units[-1]
                        if c["kind"] == "h4" and k == "h4" and c["path"] == arr[0]["path"]:
                            arr.append(c)
                        elif c["kind"] != "h4" and k != "h4":
                            arr.append(c)
                        else:
                            units.append([c["kind"], [c]])

                    if any(u[0] == "h4" for u in units):
                        pieces = []
                        cur: list[dict] = []
                        cur_len = 0
                        for k, arr in units:
                            ul = unit_len(arr)
                            if k == "h4" and is_independent_h4(arr):
                                if cur:
                                    pieces.append(cur)
                                    cur, cur_len = [], 0
                                if ul <= 1500:
                                    pieces.append(arr)
                                else:
                                    pieces.extend(split_by_l0(arr))
                            else:
                                if cur and (cur_len + ul > 1500 or cur_len >= 1000):
                                    pieces.append(cur)
                                    cur, cur_len = [], 0
                                if not cur and ul > 1500:
                                    pieces.extend(split_by_l0(arr))
                                    continue
                                cur.extend(arr)
                                cur_len += ul
                                if cur_len >= 1500:
                                    pieces.append(cur)
                                    cur, cur_len = [], 0
                        if cur:
                            pieces.append(cur)
                    else:
                        pieces = split_by_l0(run)

            first_chunk = pieces[0][0] if pieces else None
            for k_idx, piece in enumerate(pieces):
                # 条件 B 第 2..N 片：携带 H2 首块的前 250 字入口句（不进 seqs，不参与区间去重）
                prefix = ""
                if (
                    not is_table
                    and k_idx > 0
                    and len(pieces) > 1
                    and first_chunk is not None
                    and first_chunk["kind"] not in ("h4", "h3")
                    and len(first_chunk["body"]) <= 600
                ):
                    prefix = first_chunk["body"][:250].strip()
                    if prefix and not prefix.endswith((".", "!", "?")):
                        prefix = prefix.rsplit(" ", 1)[0] + " ..."

                body = render_body(piece, h2_label)
                if prefix and len(body) + len(prefix) + 1 <= 1500:
                    body = prefix + "\n" + body
                elif prefix:
                    prefix = ""
                text = f"[{title}] {body}" if h2 == "__root__" else f"[{title} > {h2}] {body}"
                seqs = [c["seq"] for c in piece]
                slices.append(
                    {
                        "slice_id": 0,
                        "article_id": aid,
                        "title": title,
                        "h2_key": h2,
                        "h2_label": h2_label,
                        "path": piece[0]["path"],
                        "kind": "table" if is_table else "prose",
                        "is_table": is_table,
                        "start_seq": seqs[0],
                        "end_seq": seqs[-1],
                        "seqs": seqs,
                        "body": body,
                        "text": text,
                        "chars": len(body),
                        "prefix_chars": len(prefix),
                        "part_index": k_idx,
                        "part_count": len(pieces),
                        "doctype": doctype,
                        "article_type": article_type,
                    }
                )

    # 规则 2：长文极短导语前置合并（首片为 <220 字 __root__ 且紧邻下一片非表格、合并 <= 1500 字）
    if (
        merge_root_intro
        and len(slices) >= 2
        and slices[0]["h2_key"] == "__root__"
        and slices[0]["chars"] < 220
        and slices[0]["end_seq"] + 1 == slices[1]["start_seq"]
        and not slices[1]["is_table"]
        and slices[0]["chars"] + slices[1]["chars"] + 2 <= 1500
    ):
        s0, s1 = slices[0], slices[1]
        merged = s0["body"].strip() + "\n\n" + s1["body"].strip()
        s1["body"] = merged
        s1["chars"] = len(merged)
        s1["start_seq"] = s0["start_seq"]
        s1["seqs"] = s0["seqs"] + s1["seqs"]
        s1["text"] = f"[{title}] {merged}" if s1["h2_key"] == "__root__" else f"[{title} > {s1['h2_key']}] {merged}"
        slices.pop(0)
        stat["root_merged"] += 1

    # 覆盖校验：每个 L0 块恰好进一个父片
    assigned = [s for sl in slices for s in sl["seqs"]]
    assert len(assigned) == len(items), f"{aid}: seq 覆盖不完整 {len(assigned)} != {len(items)}"
    assert len(set(assigned)) == len(assigned), f"{aid}: seq 重复"
    assert set(assigned) == {c["seq"] for c in items}
    for i, s in enumerate(slices):
        s["slice_id"] = i  # 篇内先编号，全局编号在外部重排
    return slices, stat


def build_slices(
    chunks: list[dict],
    kb: dict[str, dict],
    doctype: dict[str, str],
    short_article_max: int = 0,
    merge_root_intro: bool = False,
):
    by_art: dict[str, list[dict]] = defaultdict(list)
    for c in chunks:
        by_art[c["article_id"]].append(c)

    all_slices: list[dict] = []
    stat: Counter = Counter()
    for aid, items in by_art.items():
        title = kb.get(aid, {}).get("title") or items[0]["path"].split(" > ")[0]
        full_len = len(article_body(kb, aid)) if aid in kb else None
        sl, st = build_article_slices(
            aid,
            items,
            title,
            doctype.get(aid, ""),
            kb.get(aid, {}).get("article_type", "article"),
            short_article_max=short_article_max,
            merge_root_intro=merge_root_intro,
            full_body_len=full_len,
        )
        stat.update(st)
        for s in sl:
            s["slice_id"] = len(all_slices)
            all_slices.append(s)

    # 文章级索引
    art_slices: dict[str, list[int]] = defaultdict(list)
    chunk_to_slice = {}
    for s in all_slices:
        art_slices[s["article_id"]].append(s["slice_id"])
        for seq in s["seqs"]:
            chunk_to_slice[(s["article_id"], seq)] = s["slice_id"]

    l0_to_slice = [chunk_to_slice[(c["article_id"], c["seq"])] for c in chunks]
    return all_slices, l0_to_slice, art_slices, stat


def build_skeletons(articles: list[str], chunks: list[dict], kb: dict[str, dict]) -> tuple[list[str], list[str]]:
    """文章骨架：[Title] + intro 前 300 字 + 全篇 H2/H4 目录树。仅参与本地打分，不进 Prompt。"""
    by_art: dict[str, list[dict]] = defaultdict(list)
    for c in chunks:
        by_art[c["article_id"]].append(c)
    ids: list[str] = []
    texts: list[str] = []
    for aid in articles:
        items = sorted(by_art.get(aid, []), key=lambda x: x["seq"])
        if not items:
            continue
        title = kb.get(aid, {}).get("title") or items[0]["path"].split(" > ")[0]
        intro = ""
        for c in items:
            if c["kind"] == "intro":
                intro = c["body"][:300]
                break
        if not intro:
            intro = items[0]["body"][:200]
        heads: list[str] = []
        for c in items:
            for p in c["path"].split(" > ")[1:]:
                if p and p not in heads:
                    heads.append(p)
        txt = f"[{title}] {intro}\n" + " | ".join(heads[:50])
        ids.append(aid)
        texts.append(txt[:800])
    return ids, texts


# --------------------------------------------------------------------------- #
# 查询补词：17 轮为主，16 轮交叉校验产品线
# --------------------------------------------------------------------------- #
def load_terms16() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    if not TERMS16_PATH.exists():
        return out
    with TERMS16_PATH.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                r = json.loads(line)
                out[r["qid"]] = list(r.get("terms") or [])
    return out


def qexp_with_guard(
    qid: str,
    question: str,
    terms17: list[str],
    expanded17: str,
    terms16: dict[str, list[str]],
    glossary: dict,
) -> dict:
    """非对称补词：向量只用原句；BM25 用 17 轮词表，16 轮做产品线交叉校验。"""
    qpl = product_lines_in(question, glossary)
    t16 = terms16.get(qid, [])
    p16: set[str] = set()
    for t in t16:
        p16 |= product_lines_in(t, glossary)
    p17: set[str] = set()
    for t in terms17:
        p17 |= product_lines_in(t, glossary)

    if qpl:
        allowed = set(qpl)
    elif p16 and p17:
        allowed = p16 & p17
    elif (p16 and not p17) or (p17 and not p16):
        allowed = set()
    else:
        allowed = set()

    # 问的是第三方支付商（Square/PayPal/Stripe…）时，补词若把 Wix Payments 顶上来，属于竞品误判。
    q_low = question.lower()
    q_third = {e["canonical"] for e in match_glossary(question, glossary["third_party"])}
    pay_competitor = (
        any(k in q_low for k in ("square", "paypal", "stripe"))
        and "wix payments" not in q_low
    )
    if q_third and any(k in q_low for k in ("payment provider", "payment processor")):
        pay_competitor = True
    if pay_competitor:
        allowed.discard("Wix Payments")

    kept: list[str] = []
    dropped: list[str] = []
    for t in terms17:
        tpl = product_lines_in(t, glossary)
        if tpl and not (tpl & allowed):
            dropped.append(t)
            continue
        kept.append(t)

    # 0 Token 术语表补词：把问句里出现的核心词规范化后追加（最多 5 条）
    gloss = [e["canonical"] for e in match_glossary(question, glossary["terms"]) if e.get("type") != "product_line"]
    extra: list[str] = []
    low_exp = expanded17.lower()
    for g in gloss:
        if g.lower() not in low_exp and g not in extra:
            extra.append(g)
    extra = extra[:5]

    expanded = " ".join([*kept, *extra, question]).strip()
    return {
        "expanded": expanded,
        "kept_terms": kept,
        "dropped_terms": dropped,
        "glossary_extra": extra,
        "question_product_lines": sorted(qpl),
        "allowed_product_lines": sorted(allowed),
        "p16": sorted(p16),
        "p17": sorted(p17),
    }


# --------------------------------------------------------------------------- #
# 检索与重排
# --------------------------------------------------------------------------- #
def normalize(v: np.ndarray) -> np.ndarray:
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


def topk_indices(scores: np.ndarray, k: int) -> list[int]:
    k = min(k, len(scores))
    idx = np.argpartition(-scores, k - 1)[:k]
    return idx[np.argsort(-scores[idx], kind="stable")].tolist()


def channel_ranked_slices(
    article_rank: list[str],
    art_slices: dict[str, list[int]],
    score_vec: np.ndarray,
) -> list[tuple[int, int]]:
    """文章级通道 → 每篇取该查询下分数最高的父片，按文章名次给 rank。"""
    out: list[tuple[int, int]] = []
    seen: set[int] = set()
    for rank, aid in enumerate(article_rank, 1):
        sids = art_slices.get(aid) or []
        if not sids:
            continue
        sid = max(sids, key=lambda i: float(score_vec[i]))
        if sid in seen:
            continue
        seen.add(sid)
        out.append((sid, rank))
    return out


def choose_candidates(
    qv: np.ndarray,
    V0: np.ndarray,
    Vs: np.ndarray,
    Vk: np.ndarray,
    l0_to_slice: list[int],
    slices: list[dict],
    art_slices: dict[str, list[int]],
    skel_ids: list[str],
    bm_article: ArticleBM25,
    bm_slice: ChunkBM25,
    expanded: str,
    n_rrf: int = 100,
    floor: int = 15,
) -> tuple[list[dict], dict]:
    s0 = V0 @ qv
    ss = Vs @ qv
    sk = Vk @ qv

    # 向量三路
    l0_idx = topk_indices(s0, 200)
    dense_l0: list[tuple[int, int]] = []
    seen = set()
    for rank, i in enumerate(l0_idx, 1):
        sid = l0_to_slice[int(i)]
        if sid in seen:
            continue
        seen.add(sid)
        dense_l0.append((sid, rank))

    slice_idx = topk_indices(ss, 200)
    dense_slice = [(int(i), rank) for rank, i in enumerate(slice_idx, 1)]

    skel_idx = topk_indices(sk, 100)
    skel_rank = [skel_ids[int(i)] for i in skel_idx]
    dense_skel = channel_ranked_slices(skel_rank, art_slices, ss)

    # 词法两路
    a_scores = bm_article.scores(expanded)
    a_idx = topk_indices(a_scores, 100)
    art_rank = [bm_article.ids[int(i)] for i in a_idx]
    bm_article_ch = channel_ranked_slices(art_rank, art_slices, bm_slice_scores(bm_slice, expanded, len(slices)))
    bm_scores = bm_slice_scores(bm_slice, expanded, len(slices))
    bm_idx = topk_indices(bm_scores, 150)
    bm_slice_ch = [(int(i), rank) for rank, i in enumerate(bm_idx, 1)]

    channels = {
        "dense_slice": dense_slice,
        "dense_l0": dense_l0,
        "dense_skel": dense_skel,
        "bm25_article": bm_article_ch,
        "bm25_slice": bm_slice_ch,
    }

    rrf_total: dict[int, float] = defaultdict(float)
    dense_rrf: dict[int, float] = defaultdict(float)
    bm25_rrf: dict[int, float] = defaultdict(float)
    for name, ranked in channels.items():
        w = CHANNEL_W[name]
        for sid, rank in ranked:
            v = w / (RRF_K + rank)
            rrf_total[sid] += v
            if name in DENSE_CHANNELS:
                dense_rrf[sid] += v
            else:
                bm25_rrf[sid] += v

    dense_order = sorted(dense_rrf, key=lambda s: (-dense_rrf[s], s))
    bm25_order = sorted(bm25_rrf, key=lambda s: (-bm25_rrf[s], s))
    rrf_order = sorted(rrf_total, key=lambda s: (-rrf_total[s], s))

    pool: list[int] = []
    seen_pool: set[int] = set()
    for sid in dense_order[:floor] + bm25_order[:floor]:
        if sid not in seen_pool:
            seen_pool.add(sid)
            pool.append(sid)
    for sid in rrf_order:
        if len(pool) >= n_rrf:
            break
        if sid not in seen_pool:
            seen_pool.add(sid)
            pool.append(sid)

    cands = []
    for sid in pool:
        s = slices[sid]
        cands.append({**s, "rrf": rrf_total.get(sid, 0.0)})
    diag = {
        "pool": len(cands),
        "dense_floor": len(dense_order[:floor]),
        "bm25_floor": len(bm25_order[:floor]),
        "channel_sizes": {k: len(v) for k, v in channels.items()},
    }
    return cands, diag


def bm_slice_scores(bm_slice: ChunkBM25, query: str, n: int) -> np.ndarray:
    """ChunkBM25 只暴露 topk；这里复用它的倒排表算全量分数。"""
    s = np.zeros(n, dtype=np.float32)
    k1, b, avg = bm_slice.k1, bm_slice.b, bm_slice.avgdl
    for t in tokenize_split(query):
        ent = bm_slice.post.get(t)
        if ent is None:
            continue
        ids, tfs, idf = ent
        dl_sub = bm_slice.dl[ids]
        s[ids] += idf * tfs * (k1 + 1.0) / (tfs + k1 * (1.0 - b + b * dl_sub / avg))
    return s


def rerank_pool_batched(
    qid: str,
    question: str,
    cands: list[dict],
    key: str,
    base: str,
    batch: int = RERANK_BATCH,
) -> list[float]:
    docs = [c["text"] for c in cands]
    out: list[float] = []
    for s in range(0, len(docs), batch):
        out.extend(rerank_docs(question, docs[s : s + batch], key, base))
    return out


def run_rerank(
    qs: list[dict],
    cands_by_q: dict[str, list[dict]],
    key: str,
    base: str,
    workers: int = 6,
    rerank_cache_path: Path = RERANK_CACHE,
    rerank_fallback_path: Path | None = None,
) -> tuple[dict[str, list[float]], int]:
    cache: dict[str, tuple[list[int], list[float]]] = {}
    for p in (rerank_fallback_path, rerank_cache_path):
        if p is not None and p.exists():
            with p.open(encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        r = json.loads(line)
                        cache[r["qid"]] = (r.get("ids") or [], r.get("scores") or [])

    scores_map: dict[str, list[float]] = {}
    todo: list[dict] = []
    for q in qs:
        qid = q["qid"]
        ids = [c["slice_id"] for c in cands_by_q[qid]]
        hit = cache.get(qid)
        if hit and hit[0] == ids and len(hit[1]) == len(ids):
            scores_map[qid] = hit[1]
        else:
            todo.append(q)

    print(f"[rerank] 缓存命中 {len(scores_map)}/{len(qs)} | 待跑 {len(todo)}", flush=True)
    if not todo:
        return scores_map, 0

    lock = threading.Lock()
    t0 = time.time()
    done = [0]

    def work(q: dict):
        qid = q["qid"]
        sc = rerank_pool_batched(qid, q["question"], cands_by_q[qid], key, base)
        return qid, sc

    rerank_cache_path.parent.mkdir(parents=True, exist_ok=True)
    with rerank_cache_path.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(work, q): q["qid"] for q in todo}
        for fu in as_completed(futs):
            qid, sc = fu.result()
            scores_map[qid] = sc
            ids = [c["slice_id"] for c in cands_by_q[qid]]
            with lock:
                fh.write(json.dumps({"qid": qid, "ids": ids, "scores": sc}, ensure_ascii=False) + "\n")
                fh.flush()
                done[0] += 1
                if done[0] % 5 == 0 or done[0] == len(todo):
                    print(f"  [rerank] {done[0]}/{len(todo)} ({time.time()-t0:.0f}s)", flush=True)
    return scores_map, len(todo)


# --------------------------------------------------------------------------- #
# 装配：动态配额 + 条件回扩 + 8,500 字硬封顶
# --------------------------------------------------------------------------- #
STEP_RE = re.compile(
    r"\b(steps?|click|select|choose|tap|navigate|go to|enter your|open the|from the dashboard)\b",
    re.I,
)
FEATURE_Q_RE = re.compile(
    r"\b(request|feature|suggest|wish|would like|ability to|support for|can you add|is it possible to add)\b",
    re.I,
)
FAQ_RE = re.compile(r"\bfaqs?\b|frequently asked", re.I)


def article_body(kb: dict[str, dict], aid: str) -> str:
    contents = kb.get(aid, {}).get("contents", "")
    title = kb.get(aid, {}).get("title", "")
    if title and contents.startswith(title):
        contents = contents[len(title) :].lstrip("\n")
    return contents.strip()


def has_step_content(body: str, doctype: str) -> bool:
    if doctype in ("howto", "troubleshoot"):
        return True
    return bool(STEP_RE.search(body))


def trim_text(text: str, limit: int) -> str:
    if limit <= 0:
        return ""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    # 尽量在句末/段末落刀
    floor = int(limit * 0.55)
    best = max(cut.rfind(". "), cut.rfind(".\n"), cut.rfind("? "), cut.rfind("! "), cut.rfind("\n"))
    if best >= floor:
        cut = cut[: best + 1]
    return cut.rstrip()


def merge_small_slices(
    picked: list[dict],
    cands: list[dict],
    merge_budget_max: int = 900,
    all_slices: list[dict] | None = None,
    merge_min: int = 600,
    start_idx: int = 0,
    max_body_chars: int = 550,
) -> list[dict]:
    """<max_body_chars 的命中片与同篇相邻片合并到 600–1,500 字；不新增槽位。"""
    body_used = sum(len(p["body"]) + 2 for p in picked)
    merge_budget = max(0, min(merge_budget_max, 8300 - body_used - 90 * len(picked)))

    for c in list(picked)[start_idx:]:
        if merge_budget <= 0:
            break
        if c.get("expanded") in ("full_article", "depth_full", "pyramid_expand") or c["chars"] >= max_body_chars:
            continue
        pool_same = sorted(
            [
                x for x in (all_slices or cands)
                if x["article_id"] == c["article_id"] and x["slice_id"] != c["slice_id"]
            ],
            key=lambda x: (x["start_seq"], x["end_seq"]),
        )
        cur_len = c["chars"]
        cur_min, cur_max = c["start_seq"], c["end_seq"]
        parts = [(c["start_seq"], c["body"])]
        merged_ids = {c["slice_id"]}
        grew = True
        while grew and cur_len < merge_min:
            grew = False
            for x in pool_same:
                if x["slice_id"] in merged_ids:
                    continue
                if x["end_seq"] == cur_min - 1 or x["start_seq"] == cur_max + 1:
                    room = min(1500 - cur_len, merge_budget)
                    if room < 150:
                        continue
                    if len(x["body"]) + 2 <= room:
                        piece = x["body"]
                        end_seq = x["end_seq"]
                    elif merge_min >= 900:
                        piece = trim_text(x["body"], room - 2)
                        end_seq = x["start_seq"] if len(piece) < len(x["body"]) else x["end_seq"]
                    else:
                        continue
                    if len(piece) < 120:
                        continue
                    parts.append((x["start_seq"], piece))
                    merged_ids.add(x["slice_id"])
                    merge_budget -= len(piece) + 2
                    cur_len += len(piece) + 2
                    cur_min = min(cur_min, x["start_seq"])
                    cur_max = max(cur_max, end_seq)
                    grew = True
                    break
        if len(merged_ids) > 1:
            c["body"] = "\n\n".join(b for _, b in sorted(parts))
            c["chars"] = len(c["body"])
            c["start_seq"], c["end_seq"] = cur_min, cur_max
            c["expanded"] = "upward_merge"
    return picked


_Q_EDITOR_PATTERNS = {
    "wix_editor": re.compile(r"\bwix\s+editor\b", re.I),
    "editor_x": re.compile(r"\beditor\s+x\b", re.I),
    "studio": re.compile(r"\b(?:studio\s+editor|wix\s+studio)\b", re.I),
    "adi": re.compile(r"\b(?:wix\s+adi|adi)\b", re.I),
}
_TITLE_EDITOR_PREFIXES = (
    ("wix editor:", "wix_editor"),
    ("editor x:", "editor_x"),
    ("studio editor:", "studio"),
    ("wix studio:", "studio"),
    ("wix adi:", "adi"),
    ("adi:", "adi"),
)
_POS_Q_RE = re.compile(
    r"\b(pos|point of sale|retail|card reader|terminal|receipt printer|cash drawer|barcode|in[- ]person)\b",
    re.I,
)
_POS_TITLE_PREFIXES = ("wix retail pos:", "wix mobile pos:")
_THIRD_PARTY_CHANNEL_RE = re.compile(
    r"\b(wish|etsy|amazon|ebay|printful|modalyst|shipstation|aliexpress|tiktok\s+shop)\b",
    re.I,
)
_ACTION_H2_RE = re.compile(r"^(to\b|how\s+to\b|how\s+do\s+i\b|step\b|tips\b)", re.I)


def question_editors(question: str) -> set[str]:
    q = question or ""
    return {k for k, pat in _Q_EDITOR_PATTERNS.items() if pat.search(q)}


def title_editor_prefix(title: str) -> str | None:
    low = (title or "").lower().lstrip()
    for pref, key in _TITLE_EDITOR_PREFIXES:
        if low.startswith(pref):
            return key
    return None


def strip_editor_prefix(title: str) -> tuple[str, str | None]:
    """剥离标题中的编辑器前缀，返回 (normalized_base_title, editor_key_or_None)。"""
    raw = (title or "").strip()
    low = raw.lower()
    for pref, key in _TITLE_EDITOR_PREFIXES:
        if low.startswith(pref):
            return low[len(pref) :].strip(), key
    return low, None


def _strip_slice_prefix(s: dict) -> str:
    """去除 Condition B 第 2..N 片头部的重复导语 prefix_chars。"""
    body = s.get("body", "")
    pc = int(s.get("prefix_chars") or 0)
    if pc > 0 and len(body) > pc:
        return body[pc:].lstrip("\n")
    return body


def _logit(p: float) -> float:
    p = min(max(float(p), 1e-6), 1.0 - 1e-6)
    return math.log(p / (1.0 - p))


def _art_prior_mult(
    title: str,
    article_type: str,
    q_feature: bool,
    q_pl: set[str],
    q_pay_competitor: bool,
    glossary: dict,
    q_editors: set[str] | None = None,
    editor_ortho: bool = False,
    question: str = "",
    v44: bool = False,
) -> tuple[float, bool, bool, bool]:
    mult = 1.0
    if article_type == "feature_request" and not q_feature:
        mult *= 0.85
    cpl = best_product_line(title, glossary)
    ed_conflict = False
    pos_conflict = False
    t_ed = title_editor_prefix(title)
    if v44:
        if q_editors and len(q_editors) == 1:
            if t_ed and t_ed not in q_editors:
                mult *= 0.80
                ed_conflict = True
        elif not q_editors:
            if t_ed in ("studio", "editor_x", "adi"):
                mult *= 0.85
                ed_conflict = True
        if not _POS_Q_RE.search(question or "") and (title or "").lower().lstrip().startswith(_POS_TITLE_PREFIXES):
            mult *= 0.78
            pos_conflict = True
        t_ch = {" ".join(m.group(1).lower().split()) for m in _THIRD_PARTY_CHANNEL_RE.finditer(title or "")}
        q_ch = {" ".join(m.group(1).lower().split()) for m in _THIRD_PARTY_CHANNEL_RE.finditer(question or "")}
        if t_ch and not (t_ch & q_ch):
            mult *= 0.78
        pl_conflict = (
            bool(q_pl and cpl and cpl not in q_pl)
            or bool(q_pay_competitor and cpl == "Wix Payments")
        )
    else:
        if editor_ortho and q_editors and len(q_editors) == 1:
            if t_ed and t_ed not in q_editors:
                mult *= 0.80
                ed_conflict = True
        pl_conflict = (
            bool(q_pl and cpl and cpl not in q_pl)
            or bool(q_pay_competitor and cpl == "Wix Payments")
            or ed_conflict
        )
    if q_pl and cpl and cpl not in q_pl:
        mult *= 0.65
    elif q_pl and cpl:
        mult *= 1.03
    if q_pay_competitor and cpl == "Wix Payments":
        mult *= 0.70
    return mult, pl_conflict, ed_conflict, pos_conflict


def _resolve_root_guard(
    c: dict,
    art_cands: list[dict],
    art_all: list[dict],
) -> dict:
    """规则 3：单切片短文永不拒收；多切片文章单独命中 <220 字 __root__ 时顺延替换为下一片。"""
    if len(art_all) <= 1:
        return dict(c)
    if not (c["chars"] < 220 and c["h2_key"] == "__root__"):
        return dict(c)
    nxt = next((x for x in art_all if x["start_seq"] == c["end_seq"] + 1), None)
    if nxt is None:
        nxt = next((x for x in art_cands if not (x["chars"] < 220 and x["h2_key"] == "__root__")), None)
    if nxt is None:
        return dict(c)
    return {
        **nxt,
        "rrf": c["rrf"],
        "rerank": c["rerank"],
        "final": c["final"],
        "replaced_root": True,
    }


def _merge_segs_into(c: dict, segs: list[dict], tag: str) -> None:
    segs.sort(key=lambda z: (z["start_seq"], z["end_seq"]))
    rendered_segs: list[str] = []
    prev_h2 = segs[0]["h2_label"] if segs[0]["h2_key"] != "__root__" else None
    for idx_s, s in enumerate(segs):
        txt_s = s["body"].strip()
        if not txt_s:
            continue
        if idx_s > 0 and s["h2_key"] != "__root__" and s["h2_label"] != prev_h2:
            rendered_segs.append(f"[{s['h2_label']}]\n{txt_s}")
            prev_h2 = s["h2_label"]
        else:
            rendered_segs.append(txt_s)
    c["h2_key"] = segs[0]["h2_key"]
    c["h2_label"] = segs[0]["h2_label"]
    c["body"] = "\n\n".join(rendered_segs)
    c["chars"] = len(c["body"])
    c["start_seq"] = min(s["start_seq"] for s in segs)
    c["end_seq"] = max(s["end_seq"] for s in segs)
    c["expanded"] = tag


def _expand_with_best_second(
    c: dict,
    cands: list[dict],
    art_all: list[dict],
    max_cap: int,
    headroom: int,
    min_rerank: float,
    tag: str,
) -> int:
    cur_len = len(c["body"])
    used_iv = [(c["start_seq"], c["end_seq"])]
    chosen_ids = {c["slice_id"]}
    for s2 in cands:
        if s2["slice_id"] in chosen_ids:
            continue
        if any(not (s2["end_seq"] < a or s2["start_seq"] > b) for a, b in used_iv):
            continue
        if s2["chars"] < 220 and s2["h2_key"] == "__root__" and len(art_all) > 1:
            continue
        if s2["rerank"] < min_rerank:
            break
        extra_h2 = len(s2["h2_label"]) + 4 if s2["h2_key"] != "__root__" and s2["h2_label"] != c["h2_label"] else 0
        txt2 = s2["body"].strip()
        add_len = len(txt2) + 2 + extra_h2
        picked_s2: dict | None = None
        if cur_len + add_len <= max_cap and add_len <= headroom:
            picked_s2 = dict(s2)
        else:
            avail = min(max_cap - cur_len, headroom) - 2 - extra_h2
            if avail >= 300:
                trimmed = trim_text(txt2, avail)
                if len(trimmed) >= 250:
                    picked_s2 = {**s2, "body": trimmed, "chars": len(trimmed)}
                    add_len = len(trimmed) + 2 + extra_h2
        if picked_s2 is not None:
            _merge_segs_into(c, [dict(c), picked_s2], tag)
            return headroom - add_len
    return headroom


def assemble_v4(
    qid: str,
    question: str,
    cands: list[dict],
    rerank_scores: list[float],
    kb: dict[str, dict],
    glossary: dict,
    budget: int = MAX_TOTAL_CHARS,
    depth_top: int = 0,
    merge_budget_max: int = 900,
    max_docs: int = 10,
    all_slices: list[dict] | None = None,
    cap_mode: str = "one",
    merge_min: int = 600,
    art_all_map: dict[str, list[dict]] | None = None,
    editor_ortho: bool = False,
    step_a_trim: bool = False,
    tight_reserve: bool = False,
    twin_split: bool = False,
    rank45_expand: bool = False,
    use_jev: bool = False,
    jev_top: int = 5,
    jev_model: str = "jev-latest",
) -> tuple[list[dict], dict]:
    if not cands:
        return [], {"mode": "empty", "n_docs": 0, "n_segments": 0}

    q_low = question.lower()
    q_feature = bool(FEATURE_Q_RE.search(q_low))
    q_pl = product_lines_in(question, glossary)
    q_editors = question_editors(question) if editor_ortho else set()
    q_pay_competitor = (
        any(k in q_low for k in ("square", "paypal", "stripe")) and "wix payments" not in q_low
    )

    if art_all_map is None:
        tmp_map: dict[str, list[dict]] = defaultdict(list)
        for s in (all_slices or cands):
            tmp_map[s["article_id"]].append(s)
        art_all_map = {
            aid: sorted(sls, key=lambda x: (x["start_seq"], x["end_seq"]))
            for aid, sls in tmp_map.items()
        }

    # 1. 篇内选段 = 100% 纯 Reranker；严禁 bnorm 参与篇内或头部篇间排序
    by_art: dict[str, list[dict]] = defaultdict(list)
    for i, c in enumerate(cands):
        aid = c["article_id"]
        by_art[aid].append({**c, "rerank": float(rerank_scores[i])})

    art_records: list[dict] = []
    for aid, sls in by_art.items():
        sls.sort(key=lambda x: (-x["rerank"], x["slice_id"]))
        best = sls[0]
        if (
            step_a_trim
            and best["rerank"] >= 0.999
            and best["h2_key"] != "__root__"
            and best.get("part_count", 1) > 1
        ):
            tied = [
                s for s in sls
                if s["h2_key"] == best["h2_key"]
                and s["rerank"] >= 0.999
                and (best["rerank"] - s["rerank"]) <= 0.0002
            ]
            if tied:
                best = min(tied, key=lambda x: (x.get("part_index", 0), x["start_seq"]))
        title = kb.get(aid, {}).get("title") or best.get("title", "")
        atype = kb.get(aid, {}).get("article_type") or best.get("article_type", "article")
        mult, pl_conflict, _, _ = _art_prior_mult(
            title, atype, q_feature, q_pl, q_pay_competitor, glossary,
            q_editors=q_editors, editor_ortho=editor_ortho,
        )
        art_final = best["rerank"] * mult
        best_copy = {**best, "final": art_final}
        rep = _resolve_root_guard(best_copy, sls, art_all_map.get(aid, [best_copy]))
        rep["final"] = art_final
        art_records.append(
            {
                "article_id": aid,
                "art_final": art_final,
                "best_rerank": best["rerank"],
                "max_rrf": max(x["rrf"] for x in sls),
                "pl_conflict": pl_conflict,
                "rep": rep,
                "cands": sls,
            }
        )

    art_records.sort(key=lambda x: (-x["art_final"], x["rep"]["slice_id"]))
    top1_art_final = art_records[0]["art_final"]
    top2_art_final = art_records[1]["art_final"] if len(art_records) > 1 else 0.0
    single_doc = (top1_art_final - top2_art_final) >= 0.08
    thresh = max(0.08, top1_art_final * 0.30)

    # 2. 先选 Top-9（或 max_docs-1）独立文章，保留第 10 槽做词法 RRF 保底位
    reserve_lexical = max_docs >= 10
    head_limit = (max_docs - 1) if reserve_lexical else max_docs
    picked_records: list[dict] = []
    selected_aids: set[str] = set()
    for rec in art_records:
        if len(picked_records) >= head_limit:
            break
        if len(picked_records) >= 3 and rec["art_final"] < thresh:
            break
        picked_records.append(rec)
        selected_aids.add(rec["article_id"])

    lexical_used = False
    if reserve_lexical and len(picked_records) < max_docs:
        need_lex_floor = (len(art_records) <= head_limit) or (art_records[head_limit]["art_final"] < 0.99)
        rrf_top5 = sorted(art_records, key=lambda x: (-x["max_rrf"], -x["art_final"], x["rep"]["slice_id"]))[:5]
        lex_cands = [
            rec for rec in rrf_top5
            if rec["article_id"] not in selected_aids
            and not rec["pl_conflict"]
            and rec["best_rerank"] >= 0.90
        ]
        if need_lex_floor and lex_cands:
            chosen_lex = lex_cands[0]
            chosen_lex["rep"]["expanded"] = "lexical_floor"
            picked_records.append(chosen_lex)
            selected_aids.add(chosen_lex["article_id"])
            lexical_used = True
        else:
            for rec in art_records:
                if rec["article_id"] not in selected_aids and (len(picked_records) < 3 or rec["art_final"] >= thresh):
                    picked_records.append(rec)
                    selected_aids.add(rec["article_id"])
                    break

    picked: list[dict] = [rec["rep"] for rec in picked_records]

    # 先保底 10 篇基线：Rank 4..10 软封顶 680 字，算出可用扩张余量 headroom
    tail_cap = 680
    for i in range(3, len(picked)):
        if len(picked[i]["body"]) > tail_cap:
            picked[i]["body"] = trim_text(picked[i]["body"], tail_cap)
            picked[i]["chars"] = len(picked[i]["body"])

    def _est_doc_len(seg: dict) -> int:
        title = kb.get(seg["article_id"], {}).get("title") or seg["title"]
        h2_extra = len(seg["h2_label"]) + 4 if seg["h2_key"] != "__root__" else 0
        return len(title) + h2_extra + len(seg["body"]) + 18

    base_total = sum(_est_doc_len(c) for c in picked) + len(picked)
    headroom = max(0, (budget - 80) - base_total)

    # 3a. 同名双胞胎配额平分（省出字数存入专属 twin_budgets，不混入公共 headroom）
    twin_caps: dict[int, int] = {}
    twin_pairs: list[tuple[int, int]] = []
    twin_budgets: dict[int, int] = {}
    if twin_split:
        seen_titles: dict[str, int] = {}
        for idx_r, rec_r in enumerate(picked_records):
            t_low = (kb.get(rec_r["article_id"], {}).get("title") or picked[idx_r].get("title", "")).strip().lower()
            if not t_low:
                continue
            if t_low in seen_titles:
                i_first = seen_titles[t_low]
                if i_first < 3 and i_first not in twin_caps:
                    twin_caps[i_first] = 1050
                    twin_pairs.append((i_first, idx_r))
                    if len(picked[i_first]["body"]) > 1050:
                        old_l = len(picked[i_first]["body"])
                        picked[i_first]["body"] = trim_text(picked[i_first]["body"], 1050)
                        picked[i_first]["chars"] = len(picked[i_first]["body"])
                        twin_budgets[idx_r] = max(0, old_l - len(picked[i_first]["body"]))
                break
            seen_titles[t_low] = idx_r

    # 3. 金字塔深度分配（严格仅在 headroom 内扩张，绝不挤爆尾部篇数）：
    #    - Top-1..2 加置信门控触发 <=3000 字全文回扩
    #    - 未全文回扩的 Top-1..3：纯 Reranker 第 2 高分片 + 真相邻步骤片顺延拼合到 1,300–1,750 字
    for rank, rec in enumerate(picked_records):
        if rank >= 3 or headroom < 150:
            break
        c = picked[rank]
        aid = c["article_id"]
        art_cap = twin_caps.get(rank, 1750)
        body_all = article_body(kb, aid)
        doctype = c.get("doctype", "")
        is_faq = bool(FAQ_RE.search(c.get("h2_label", "")) or FAQ_RE.search(c.get("path", "")))
        cur_len = len(c["body"])

        avail_full = headroom
        if tight_reserve and rank == 0 and len(picked_records) > 1:
            r2_rec = picked_records[1]
            r2_p = picked[1]
            r2_has_s2 = any(
                s["slice_id"] != r2_p["slice_id"]
                and (s["end_seq"] < r2_p["start_seq"] or s["start_seq"] > r2_p["end_seq"])
                and not (s["chars"] < 220 and s["h2_key"] == "__root__" and len(art_all_map.get(r2_rec["article_id"], [])) > 1)
                and s["rerank"] >= 0.98
                for s in r2_rec["cands"]
            )
            if (_logit(rec["best_rerank"]) - _logit(r2_rec["best_rerank"])) < 1.0 and r2_has_s2:
                avail_full = headroom - 550

        if (
            rank in (0, 1)
            and rank not in twin_caps
            and body_all
            and len(body_all) <= 3000
            and has_step_content(body_all[:1200], doctype)
            and not is_faq
            and rec["best_rerank"] >= 0.97
            and not rec["pl_conflict"]
        ):
            need = len(body_all) - cur_len
            if need <= avail_full:
                c["body"] = body_all
                c["chars"] = len(body_all)
                c["start_seq"] = 0
                c["end_seq"] = max(x["end_seq"] for x in art_all_map.get(aid, [c]))
                c["expanded"] = "full_article"
                headroom -= max(0, need)
                continue

        segs: list[dict] = [dict(c)]
        chosen_ids = {c["slice_id"]}
        used_iv = [(c["start_seq"], c["end_seq"])]

        # Step A：纯 Reranker 第 2 高分非重叠片（>= 0.95；超上限时在 step_a_trim 下裁剪补入）
        for s2 in rec["cands"]:
            if s2["slice_id"] in chosen_ids:
                continue
            if any(not (s2["end_seq"] < a or s2["start_seq"] > b) for a, b in used_iv):
                continue
            if s2["chars"] < 220 and s2["h2_key"] == "__root__" and len(art_all_map.get(aid, [])) > 1:
                continue
            if s2["rerank"] < 0.95:
                break
            extra_h2 = len(s2["h2_label"]) + 4 if s2["h2_key"] != "__root__" and s2["h2_label"] != c["h2_label"] else 0
            txt2 = s2["body"].strip()
            add_len = len(txt2) + 2 + extra_h2
            if cur_len + add_len <= art_cap and add_len <= headroom:
                segs.append(dict(s2))
                chosen_ids.add(s2["slice_id"])
                used_iv.append((s2["start_seq"], s2["end_seq"]))
                cur_len += add_len
                headroom -= add_len
                break
            if step_a_trim and cur_len < 1300:
                avail = min(art_cap - cur_len, headroom) - 2 - extra_h2
                if avail >= 300:
                    trimmed = trim_text(txt2, avail)
                    if len(trimmed) >= 250:
                        segs.append({**s2, "body": trimmed, "chars": len(trimmed)})
                        chosen_ids.add(s2["slice_id"])
                        used_iv.append((s2["start_seq"], s2["end_seq"]))
                        add_trim = len(trimmed) + 2 + extra_h2
                        cur_len += add_trim
                        headroom -= add_trim
                        break
            elif not step_a_trim:
                break

        # Step B：若不足 1,300 字，从全量切片 art_all_map 顺延吸纳相邻非重叠片（不跨表格、不超 headroom）
        pool_art = art_all_map.get(aid, [])
        while cur_len < min(1300, art_cap) and headroom >= 150:
            adj_cands = []
            for x in pool_art:
                if x["slice_id"] in chosen_ids:
                    continue
                if any(not (x["end_seq"] < a or x["start_seq"] > b) for a, b in used_iv):
                    continue
                if x["is_table"] != c["is_table"]:
                    continue
                extra_h2 = len(x["h2_label"]) + 4 if x["h2_key"] != "__root__" else 0
                add_len = len(x["body"].strip()) + 2 + extra_h2
                if cur_len + add_len > art_cap or add_len > headroom:
                    continue
                is_next = any(x["start_seq"] == b + 1 for _, b in used_iv)
                is_prev = any(x["end_seq"] == a - 1 for a, _ in used_iv)
                if not (is_next or is_prev):
                    continue
                same_h2 = 0 if x["h2_key"] == c["h2_key"] else 1
                dir_prio = 0 if is_next else 1
                adj_cands.append((same_h2, dir_prio, x["start_seq"], add_len, x))
            if not adj_cands:
                break
            adj_cands.sort(key=lambda t: (t[0], t[1], t[2]))
            _, _, _, add_len, x = adj_cands[0]
            segs.append(dict(x))
            chosen_ids.add(x["slice_id"])
            used_iv.append((x["start_seq"], x["end_seq"]))
            cur_len += add_len
            headroom -= add_len

        if len(segs) > 1:
            _merge_segs_into(c, segs, "pyramid_expand")

    # 3b. 同名双胞胎后一篇补段（优先消耗专属 twin_budgets，未用完再释放回公共 headroom）
    if twin_split:
        for _, i_second in twin_pairs:
            tb = twin_budgets.pop(i_second, 0)
            avail_twin = tb + headroom
            if avail_twin >= 250 and i_second < len(picked_records):
                rec2 = picked_records[i_second]
                new_avail = _expand_with_best_second(
                    picked[i_second],
                    rec2["cands"],
                    art_all_map.get(rec2["article_id"], []),
                    max_cap=1400,
                    headroom=avail_twin,
                    min_rerank=0.95,
                    tag="twin_expand",
                )
                spent = avail_twin - new_avail
                rem_tb = max(0, tb - spent)
                headroom = max(0, headroom - max(0, spent - tb)) + rem_tb
            else:
                headroom += tb

    # Rank 4..10：先执行 <550 字小片预算内向上合并，避免被 rank45_expand 抢光余量
    if merge_budget_max > 0 and headroom >= 150 and len(picked) > 3:
        before_merge = sum(len(p["body"]) for p in picked[3:])
        picked = merge_small_slices(
            picked, cands, min(merge_budget_max, headroom), all_slices, merge_min, start_idx=3, max_body_chars=550
        )
        used_merge = max(0, sum(len(p["body"]) for p in picked[3:]) - before_merge)
        headroom = max(0, headroom - used_merge)

    # 3c. Rank 4..5 条件借余量（在 upward_merge 之后使用剩余 headroom）
    if rank45_expand and headroom >= 300:
        for rank in (3, 4):
            if rank >= len(picked_records) or headroom < 300:
                break
            if picked[rank].get("expanded") == "twin_expand":
                continue
            rec45 = picked_records[rank]
            headroom = _expand_with_best_second(
                picked[rank],
                rec45["cands"],
                art_all_map.get(rec45["article_id"], []),
                max_cap=1400,
                headroom=headroom,
                min_rerank=0.99,
                tag="rank45_expand",
            )

    # 单文档高置信：带该文 intro（全文回扩已覆盖 intro 时不重复）
    if single_doc and picked and not picked[0].get("expanded"):
        aid = picked[0]["article_id"]
        if picked[0]["h2_key"] != "__root__" and picked[0]["start_seq"] > 0:
            intro = next(
                (x for x in art_all_map.get(aid, []) if x["h2_key"] == "__root__" and x["chars"] <= 320),
                None,
            )
            if intro and intro["start_seq"] < picked[0]["start_seq"] and intro["end_seq"] < picked[0]["start_seq"]:
                picked[0]["body"] = intro["body"].strip() + "\n\n" + picked[0]["body"].strip()
                picked[0]["chars"] = len(picked[0]["body"])
                picked[0]["start_seq"] = intro["start_seq"]
                picked[0]["expanded"] = "intro_attach"

    # 最后一道同文区间去重（保留更长片）
    final: list[dict] = []
    for c in picked:
        hit = next(
            (
                i for i, p in enumerate(final)
                if p["article_id"] == c["article_id"]
                and not (c["end_seq"] < p["start_seq"] or c["start_seq"] > p["end_seq"])
            ),
            None,
        )
        if hit is None:
            final.append(c)
        elif c["chars"] > final[hit]["chars"]:
            final[hit] = c

    # 渲染 [Doc i]：表头只印一次，段间 \n\n，文间 ---
    docs: "OrderedDict[str, list[dict]]" = OrderedDict()
    for c in final:
        docs.setdefault(c["article_id"], []).append(c)

    jev_pruned = 0
    if use_jev:
        from jev_client import score_chunks_for_pruning

    rendered: list[tuple[str, str]] = []
    for i, (aid, segs) in enumerate(docs.items(), 1):
        title = kb.get(aid, {}).get("title") or segs[0]["title"]
        body_parts: list[str] = []
        prev_label = None
        for s in segs:
            # H2 标签只在变化时印一次；正文里不再贴完整 path
            if s["h2_key"] != "__root__" and s["h2_label"] != prev_label:
                body_parts.append(f"[{s['h2_label']}]")
                prev_label = s["h2_label"]
            if s["body"].strip():
                body_parts.append(s["body"].strip())
        body = "\n\n".join(body_parts)
        if use_jev and i <= jev_top and len(body) >= 600:
            paras = [p.strip() for p in body.split("\n\n") if p.strip()]
            if len(paras) >= 2:
                scores_j = score_chunks_for_pruning(question, paras, model=jev_model)
                kept_p: list[str] = []
                for p_txt, sc_j in zip(paras, scores_j):
                    ks, kp = sc_j.get("keep_step"), sc_j.get("keep_prereq")
                    if ks is not None and kp is not None and ks < 0.35 and kp < 0.35:
                        jev_pruned += 1
                        continue
                    kept_p.append(p_txt)
                if not kept_p:
                    best_idx = max(
                        range(len(paras)),
                        key=lambda idx_j: (scores_j[idx_j].get("keep_step") or 0.0)
                        + (scores_j[idx_j].get("keep_prereq") or 0.0),
                    )
                    kept_p = [paras[best_idx]]
                    jev_pruned -= 1
                body = "\n\n".join(kept_p)
        text = f"[Doc {i}] {title}\n{body}"
        if i < len(docs):
            text += "\n---"
        text += "\n"
        rendered.append((aid, text))

    # 总额硬封顶：按序累加，尾部截断
    items: list[dict] = []
    remaining = budget
    truncated = False
    for aid, text in rendered:
        if remaining <= 0:
            truncated = True
            break
        if len(text) <= remaining:
            items.append(
                {
                    "article_id": aid,
                    "text": text,
                    "seq_range": [
                        min(s["start_seq"] for s in docs[aid]),
                        max(s["end_seq"] for s in docs[aid]),
                    ],
                    "score": round(max(s["final"] for s in docs[aid]), 6),
                }
            )
            remaining -= len(text)
        else:
            cut = trim_text(text, remaining)
            if len(cut) >= 250:
                items.append(
                    {
                        "article_id": aid,
                        "text": cut,
                        "seq_range": [
                            min(s["start_seq"] for s in docs[aid]),
                            max(s["end_seq"] for s in docs[aid]),
                        ],
                        "score": round(max(s["final"] for s in docs[aid]), 6),
                        "truncated": True,
                    }
                )
            truncated = True
            break

    total_chars = sum(len(x["text"]) for x in items)
    # run_agent13 用 "\n".join(contexts)，实际 prompt 还多 n-1 个分隔符；一并卡死
    while items and total_chars + len(items) - 1 > budget:
        excess = total_chars + len(items) - 1 - budget
        last = items[-1]
        if len(last["text"]) - excess >= 250:
            last["text"] = trim_text(last["text"], len(last["text"]) - excess)
            total_chars = sum(len(x["text"]) for x in items)
            break
        items.pop()
        total_chars = sum(len(x["text"]) for x in items)
    assert total_chars <= budget, f"{qid}: 超预算 {total_chars} > {budget}"

    # 诊断：同文区间重叠对数（应为 0）
    overlap_pairs = 0
    for aid, segs in docs.items():
        for i in range(len(segs)):
            for j in range(i + 1, len(segs)):
                a, b = segs[i], segs[j]
                if not (a["end_seq"] < b["start_seq"] or a["start_seq"] > b["end_seq"]):
                    overlap_pairs += 1

    diag = {
        "mode": "single" if single_doc else "multi",
        "n_docs": len(items),
        "n_segments": len(final),
        "total_chars": total_chars,
        "truncated": truncated,
        "overlap_pairs": overlap_pairs,
        "lexical_floor_used": lexical_used,
        "jev_pruned": jev_pruned,
        "expanded": sorted({c.get("expanded", "") for c in final if c.get("expanded")}),
    }
    return items, diag


# --------------------------------------------------------------------------- #
# v4.4：子场景/第三方/编辑器软降权 + 克隆折叠 + 绕过 100 池文内补片 + 13K 非对称装配
# --------------------------------------------------------------------------- #
def select_top_articles_v44(
    qid: str,
    question: str,
    cands: list[dict],
    rerank_scores: list[float],
    kb: dict[str, dict],
    glossary: dict,
    art_all_map: dict[str, list[dict]],
    max_docs: int = 10,
) -> tuple[list[dict], dict]:
    if not cands:
        return [], {"mode": "empty", "lexical_floor_used": False, "clones_folded": 0}

    q_low = question.lower()
    q_feature = bool(FEATURE_Q_RE.search(q_low))
    q_pl = product_lines_in(question, glossary)
    q_editors = question_editors(question)
    q_pay_competitor = (
        any(k in q_low for k in ("square", "paypal", "stripe")) and "wix payments" not in q_low
    )

    by_art: dict[str, list[dict]] = defaultdict(list)
    for i, c in enumerate(cands):
        by_art[c["article_id"]].append({**c, "rerank": float(rerank_scores[i])})

    art_records: list[dict] = []
    for aid, sls in by_art.items():
        sls.sort(key=lambda x: (-x["rerank"], x["slice_id"]))
        best = sls[0]
        if (
            best["rerank"] >= 0.999
            and best["h2_key"] != "__root__"
            and best.get("part_count", 1) > 1
        ):
            tied = [
                s for s in sls
                if s["h2_key"] == best["h2_key"]
                and s["rerank"] >= 0.999
                and (best["rerank"] - s["rerank"]) <= 0.0002
            ]
            if tied:
                best = min(tied, key=lambda x: (x.get("part_index", 0), x["start_seq"]))
        title = kb.get(aid, {}).get("title") or best.get("title", "")
        atype = kb.get(aid, {}).get("article_type") or best.get("article_type", "article")
        mult, pl_conflict, ed_conflict, pos_conflict = _art_prior_mult(
            title, atype, q_feature, q_pl, q_pay_competitor, glossary,
            q_editors=q_editors, editor_ortho=True, question=question, v44=True,
        )
        art_final = best["rerank"] * mult
        best_copy = {**best, "final": art_final}
        rep = _resolve_root_guard(best_copy, sls, art_all_map.get(aid, [best_copy]))
        rep["final"] = art_final
        art_records.append(
            {
                "article_id": aid,
                "title": title,
                "article_type": atype,
                "art_final": art_final,
                "best_rerank": best["rerank"],
                "max_rrf": max(x["rrf"] for x in sls),
                "pl_conflict": pl_conflict,
                "ed_conflict": ed_conflict,
                "pos_conflict": pos_conflict,
                "is_lexical_floor": False,
                "rep": rep,
                "cands": sls,
            }
        )

    art_records.sort(key=lambda x: (-x["art_final"], x["rep"]["slice_id"]))

    # 规则 B 克隆折叠：问题未提非默认编辑器时，同主题多端克隆族仅保留 1 篇
    clones_folded = 0
    if not (q_editors - {"wix_editor"}):
        by_base: dict[str, list[dict]] = defaultdict(list)
        for rec in art_records:
            base, ek = strip_editor_prefix(rec["title"])
            if ek is not None and base:
                by_base[base].append(rec)
        drop_aids: set[str] = set()
        for base, grp in by_base.items():
            if len(grp) <= 1:
                continue
            grp_sorted = sorted(grp, key=lambda x: (-x["art_final"], x["rep"]["slice_id"]))
            winner = grp_sorted[0]
            wix_ed = next((x for x in grp_sorted if strip_editor_prefix(x["title"])[1] == "wix_editor"), None)
            if wix_ed is not None and (winner["art_final"] - wix_ed["art_final"]) < 0.02:
                winner = wix_ed
            for x in grp_sorted:
                if x["article_id"] != winner["article_id"]:
                    drop_aids.add(x["article_id"])
                    clones_folded += 1
        if drop_aids:
            art_records = [r for r in art_records if r["article_id"] not in drop_aids]

    top1_art_final = art_records[0]["art_final"]
    top2_art_final = art_records[1]["art_final"] if len(art_records) > 1 else 0.0
    single_doc = (top1_art_final - top2_art_final) >= 0.08
    thresh = max(0.08, top1_art_final * 0.30)

    reserve_lexical = max_docs >= 10
    head_limit = (max_docs - 1) if reserve_lexical else max_docs
    picked_records: list[dict] = []
    selected_aids: set[str] = set()
    for rec in art_records:
        if len(picked_records) >= head_limit:
            break
        if len(picked_records) >= 3 and rec["art_final"] < thresh:
            break
        picked_records.append(rec)
        selected_aids.add(rec["article_id"])

    lexical_used = False
    if reserve_lexical and len(picked_records) < max_docs:
        need_lex_floor = (len(art_records) <= head_limit) or (art_records[head_limit]["art_final"] < 0.99)
        rrf_top5 = sorted(art_records, key=lambda x: (-x["max_rrf"], -x["art_final"], x["rep"]["slice_id"]))[:5]
        lex_cands = [
            rec for rec in rrf_top5
            if rec["article_id"] not in selected_aids
            and not rec["pl_conflict"]
            and not rec["ed_conflict"]
            and not rec["pos_conflict"]
            and rec["best_rerank"] >= 0.95
            and (q_feature or rec["article_type"] != "feature_request")
        ]
        if need_lex_floor and lex_cands:
            chosen_lex = lex_cands[0]
            chosen_lex["is_lexical_floor"] = True
            chosen_lex["rep"]["expanded"] = "lexical_floor"
            picked_records.append(chosen_lex)
            selected_aids.add(chosen_lex["article_id"])
            lexical_used = True
        else:
            for rec in art_records:
                if rec["article_id"] not in selected_aids and (len(picked_records) < 3 or rec["art_final"] >= thresh):
                    picked_records.append(rec)
                    selected_aids.add(rec["article_id"])
                    break

    return picked_records, {
        "mode": "single" if single_doc else "multi",
        "lexical_floor_used": lexical_used,
        "clones_folded": clones_folded,
    }


def run_intra_rerank(
    qs: list[dict],
    picked_by_q: dict[str, list[dict]],
    art_all_map: dict[str, list[dict]],
    cands_by_q: dict[str, list[dict]],
    scores_map: dict[str, list[float]],
    key: str,
    base: str,
    workers: int = 6,
    cache_path: Path = CACHE / "rerank_v4_4_intra_p60.jsonl",
) -> tuple[dict[str, dict[int, float]], int]:
    """对 Top-10 文档中掉在 100 池外的全量切片补算 Qwen3-Reranker-8B 分数并落独立缓存。"""
    intra_cache: dict[str, dict[int, float]] = {}
    if cache_path.exists():
        with cache_path.open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    r = json.loads(line)
                    intra_cache[r["qid"]] = {int(k): float(v) for k, v in (r.get("scores") or {}).items()}

    full_scores_by_q: dict[str, dict[int, float]] = {}
    todo: list[tuple[dict, list[dict], dict[int, float]]] = []
    for q in qs:
        qid = q["qid"]
        known: dict[int, float] = {
            c["slice_id"]: float(sc) for c, sc in zip(cands_by_q[qid], scores_map[qid])
        }
        known.update(intra_cache.get(qid, {}))
        missing: list[dict] = []
        seen_miss: set[int] = set()
        for rec in picked_by_q[qid]:
            for s in art_all_map.get(rec["article_id"], []):
                sid = s["slice_id"]
                if sid not in known and sid not in seen_miss:
                    seen_miss.add(sid)
                    missing.append(s)
        if missing:
            todo.append((q, missing, known))
        else:
            full_scores_by_q[qid] = known

    print(
        f"[intra-rerank] 缓存命中 {len(full_scores_by_q)}/{len(qs)} | 待补算 {len(todo)} 题"
        f"（共 {sum(len(m) for _, m, _ in todo)} 片）",
        flush=True,
    )
    if not todo:
        return full_scores_by_q, 0

    lock = threading.Lock()
    t0 = time.time()
    done = [0]

    def work(item: tuple[dict, list[dict], dict[int, float]]):
        q, missing, known = item
        qid = q["qid"]
        sc_list = rerank_pool_batched(qid, q["question"], missing, key, base)
        added = {s["slice_id"]: float(sc) for s, sc in zip(missing, sc_list)}
        merged_known = {**known, **added}
        persisted = {**intra_cache.get(qid, {}), **added}
        return qid, merged_known, persisted

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with cache_path.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(work, item) for item in todo]
        for fu in as_completed(futs):
            qid, merged_known, persisted = fu.result()
            full_scores_by_q[qid] = merged_known
            with lock:
                fh.write(
                    json.dumps(
                        {"qid": qid, "scores": {str(k): v for k, v in persisted.items()}},
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                fh.flush()
                done[0] += 1
                if done[0] % 5 == 0 or done[0] == len(todo):
                    print(f"  [intra-rerank] {done[0]}/{len(todo)} ({time.time()-t0:.0f}s)", flush=True)
    return full_scores_by_q, len(todo)


def assemble_v44_docs(
    qid: str,
    question: str,
    picked_records: list[dict],
    full_slice_scores: dict[int, float],
    kb: dict[str, dict],
    art_all_map: dict[str, list[dict]],
    budget: int = 13000,
    sel_diag: dict | None = None,
) -> tuple[list[dict], dict]:
    """v4.4 装配：绕过 100 池文内补片 + 短概念H2→行动H2绑定 + 长H2首片补齐 + 13K 非对称硬封顶。"""
    if not picked_records:
        return [], {"mode": "empty", "n_docs": 0, "n_segments": 0, "total_chars": 0, "overlap_pairs": 0}

    picked: list[dict] = []
    for rank, rec in enumerate(picked_records):
        aid = rec["article_id"]
        art_all = art_all_map.get(aid, [rec["rep"]])
        scored_sls = sorted(
            [{**s, "rerank": float(full_slice_scores.get(s["slice_id"], 0.0)), "final": rec["art_final"], "rrf": float(s.get("rrf", 0.0))} for s in art_all],
            key=lambda x: (-x["rerank"], x["slice_id"]),
        )
        best = scored_sls[0]
        if (
            best["rerank"] >= 0.999
            and best["h2_key"] != "__root__"
            and best.get("part_count", 1) > 1
        ):
            tied = [
                s for s in scored_sls
                if s["h2_key"] == best["h2_key"]
                and s["rerank"] >= 0.999
                and (best["rerank"] - s["rerank"]) <= 0.0002
            ]
            if tied:
                best = min(tied, key=lambda x: (x.get("part_index", 0), x["start_seq"]))

        rep = _resolve_root_guard(dict(best), scored_sls, art_all)
        rep["final"] = rec["art_final"]
        if rec.get("is_lexical_floor"):
            rep["expanded"] = "lexical_floor"

        doctype = rep.get("doctype", "")
        if rec.get("is_lexical_floor") and doctype != "overview":
            if len(rep["body"]) > 600:
                rep["body"] = trim_text(rep["body"], 600)
                rep["chars"] = len(rep["body"])
            picked.append(rep)
            continue

        body_all = article_body(kb, aid)
        is_faq = bool(FAQ_RE.search(rep.get("h2_label", "")) or FAQ_RE.search(rep.get("path", "")))
        if (
            rank in (0, 1, 2)
            and body_all
            and len(body_all) <= 2500
            and (doctype in ("howto", "troubleshoot", "overview") or has_step_content(body_all[:1200], doctype))
            and not is_faq
            and rec["best_rerank"] >= 0.96
            and not rec["pl_conflict"]
        ):
            rep["body"] = body_all
            rep["chars"] = len(body_all)
            rep["start_seq"] = 0
            rep["end_seq"] = max(x["end_seq"] for x in art_all)
            rep["expanded"] = "full_article"
            picked.append(rep)
            continue

        art_cap = 1800 if rank < 5 else 1000
        second_thresh = 0.90 if rank < 5 else 0.92
        segs: list[dict] = [dict(rep)]
        chosen_ids = {rep["slice_id"]}
        used_iv = [(rep["start_seq"], rep["end_seq"])]
        tags: list[str] = ["lexical_floor"] if rec.get("is_lexical_floor") else []

        def _segs_cur_len(seg_list: list[dict]) -> int:
            h2_p0 = {x["h2_key"] for x in seg_list if x.get("part_index", 0) == 0}
            tot = 0
            for idx_s, x in enumerate(sorted(seg_list, key=lambda z: (z["start_seq"], z["end_seq"]))):
                btxt = _strip_slice_prefix(x) if (x.get("part_index", 0) > 0 and x["h2_key"] in h2_p0) else x["body"]
                tot += len(btxt.strip()) + (2 if idx_s > 0 else 0)
            return tot

        # 从全量切片按纯 Reranker 分数补选第 2 片
        cur_len = len(rep["body"].strip())
        for s2 in scored_sls:
            if s2["slice_id"] in chosen_ids:
                continue
            if any(not (s2["end_seq"] < a or s2["start_seq"] > b) for a, b in used_iv):
                continue
            if s2["chars"] < 220 and s2["h2_key"] == "__root__" and len(art_all) > 1:
                continue
            if s2["rerank"] < second_thresh:
                break
            extra_h2 = len(s2["h2_label"]) + 4 if s2["h2_key"] != "__root__" and s2["h2_label"] != rep["h2_label"] else 0
            txt2 = s2["body"].strip()
            add_len = len(txt2) + 2 + extra_h2
            if cur_len + add_len <= art_cap:
                segs.append(dict(s2))
                chosen_ids.add(s2["slice_id"])
                used_iv.append((s2["start_seq"], s2["end_seq"]))
                cur_len += add_len
                tags.append("intra_2slice")
                break
            if (rank < 5 and cur_len < 1300) or (rank >= 5 and cur_len < art_cap):
                avail = art_cap - cur_len - 2 - extra_h2
                if avail >= 250:
                    trimmed = trim_text(txt2, avail)
                    if len(trimmed) >= 250:
                        segs.append({**s2, "body": trimmed, "chars": len(trimmed)})
                        chosen_ids.add(s2["slice_id"])
                        used_iv.append((s2["start_seq"], s2["end_seq"]))
                        cur_len += len(trimmed) + 2 + extra_h2
                        tags.append("intra_2slice")
                        break

        # 规则 ①：短概念 H2 (<400 字无步骤或导语) → 紧邻行动 H2 强制绑定
        for s in list(segs):
            if s["chars"] < 400 and (s["h2_key"] == "__root__" or not STEP_RE.search(s["body"])):
                s_next = next((x for x in art_all if x["start_seq"] == s["end_seq"] + 1), None)
                if (
                    s_next is not None
                    and s_next["slice_id"] not in chosen_ids
                    and not any(not (s_next["end_seq"] < a or s_next["start_seq"] > b) for a, b in used_iv)
                    and _ACTION_H2_RE.match(s_next["h2_label"].strip())
                ):
                    if rank < 5:
                        art_cap = max(art_cap, 2300)
                    extra_h2 = len(s_next["h2_label"]) + 4 if s_next["h2_key"] != "__root__" else 0
                    txt_n = s_next["body"].strip()
                    now_len = _segs_cur_len(segs)
                    if now_len + len(txt_n) + 2 + extra_h2 <= art_cap:
                        segs.append(dict(s_next))
                        chosen_ids.add(s_next["slice_id"])
                        used_iv.append((s_next["start_seq"], s_next["end_seq"]))
                        tags.append("action_bind")
                    else:
                        avail = art_cap - now_len - 2 - extra_h2
                        if avail >= 250:
                            trimmed = trim_text(txt_n, avail)
                            if len(trimmed) >= 250:
                                segs.append({**s_next, "body": trimmed, "chars": len(trimmed)})
                                chosen_ids.add(s_next["slice_id"])
                                used_iv.append((s_next["start_seq"], s_next["end_seq"]))
                                tags.append("action_bind")

        # 规则 ②：长 H2 中间分片 (part_index > 0) → 补齐同节 part_index == 0 首片
        for s in list(segs):
            if s.get("part_index", 0) > 0:
                s0 = next(
                    (x for x in art_all if x["h2_key"] == s["h2_key"] and x.get("part_index", 0) == 0),
                    None,
                )
                if (
                    s0 is not None
                    and s0["slice_id"] not in chosen_ids
                    and not any(not (s0["end_seq"] < a or s0["start_seq"] > b) for a, b in used_iv)
                ):
                    now_len = _segs_cur_len([*segs, s0])
                    if now_len <= art_cap:
                        segs.append(dict(s0))
                        chosen_ids.add(s0["slice_id"])
                        used_iv.append((s0["start_seq"], s0["end_seq"]))
                        tags.append("h2_head_prepend")
                    else:
                        cur_with_strip = _segs_cur_len(
                            [{**x, "part_index": x.get("part_index", 0)} for x in segs]
                        ) - (int(s.get("prefix_chars") or 0) if s.get("prefix_chars") else 0)
                        avail = art_cap - cur_with_strip - 2
                        if avail >= 400:
                            trimmed = trim_text(s0["body"].strip(), avail)
                            if len(trimmed) >= 250:
                                segs.append({**s0, "body": trimmed, "chars": len(trimmed)})
                                chosen_ids.add(s0["slice_id"])
                                used_iv.append((s0["start_seq"], s0["end_seq"]))
                                tags.append("h2_head_prepend")

        # 去除同节已有 p=0 时的第 2..N 片重复导语 prefix_chars
        h2_has_p0 = {x["h2_key"] for x in segs if x.get("part_index", 0) == 0}
        for x in segs:
            if x.get("part_index", 0) > 0 and x["h2_key"] in h2_has_p0:
                stripped = _strip_slice_prefix(x)
                if stripped != x["body"]:
                    x["body"] = stripped
                    x["chars"] = len(stripped)

        # Rank 1–5 若总字数仍不足 1,300 字，顺延吸纳相邻同质片
        cur_len = _segs_cur_len(segs)
        if rank < 5:
            while cur_len < min(1300, art_cap):
                adj_cands = []
                for x in art_all:
                    if x["slice_id"] in chosen_ids:
                        continue
                    if any(not (x["end_seq"] < a or x["start_seq"] > b) for a, b in used_iv):
                        continue
                    if x["is_table"] != rep["is_table"]:
                        continue
                    extra_h2 = len(x["h2_label"]) + 4 if x["h2_key"] != "__root__" else 0
                    add_len = len(x["body"].strip()) + 2 + extra_h2
                    if cur_len + add_len > art_cap:
                        continue
                    is_next = any(x["start_seq"] == b + 1 for _, b in used_iv)
                    is_prev = any(x["end_seq"] == a - 1 for a, _ in used_iv)
                    if not (is_next or is_prev):
                        continue
                    same_h2 = 0 if x["h2_key"] == rep["h2_key"] else 1
                    dir_prio = 0 if is_next else 1
                    adj_cands.append((same_h2, dir_prio, x["start_seq"], add_len, x))
                if not adj_cands:
                    break
                adj_cands.sort(key=lambda t: (t[0], t[1], t[2]))
                _, _, _, add_len, x = adj_cands[0]
                segs.append(dict(x))
                chosen_ids.add(x["slice_id"])
                used_iv.append((x["start_seq"], x["end_seq"]))
                cur_len += add_len
                if "pyramid_expand" not in tags:
                    tags.append("pyramid_expand")

        if len(segs) > 1:
            tag_str = "+".join(dict.fromkeys(tags)) if tags else "intra_2slice"
            _merge_segs_into(rep, segs, tag_str)
        if len(rep["body"]) > art_cap:
            rep["body"] = trim_text(rep["body"], art_cap)
            rep["chars"] = len(rep["body"])
        picked.append(rep)

    # 最后一道同文区间去重
    final: list[dict] = []
    for c in picked:
        hit = next(
            (
                i for i, p in enumerate(final)
                if p["article_id"] == c["article_id"]
                and not (c["end_seq"] < p["start_seq"] or c["start_seq"] > p["end_seq"])
            ),
            None,
        )
        if hit is None:
            final.append(c)
        elif c["chars"] > final[hit]["chars"]:
            final[hit] = c

    docs: "OrderedDict[str, list[dict]]" = OrderedDict()
    for c in final:
        docs.setdefault(c["article_id"], []).append(c)

    rendered: list[tuple[str, str]] = []
    for i, (aid, segs) in enumerate(docs.items(), 1):
        title = kb.get(aid, {}).get("title") or segs[0]["title"]
        body_parts: list[str] = []
        prev_label = None
        for s in segs:
            if s["h2_key"] != "__root__" and s["h2_label"] != prev_label:
                body_parts.append(f"[{s['h2_label']}]")
                prev_label = s["h2_label"]
            if s["body"].strip():
                body_parts.append(s["body"].strip())
        body = "\n\n".join(body_parts)
        text = f"[Doc {i}] {title}\n{body}"
        if i < len(docs):
            text += "\n---"
        text += "\n"
        rendered.append((aid, text))

    items: list[dict] = []
    remaining = budget
    truncated = False
    for aid, text in rendered:
        if remaining <= 0:
            truncated = True
            break
        if len(text) <= remaining:
            items.append(
                {
                    "article_id": aid,
                    "text": text,
                    "seq_range": [
                        min(s["start_seq"] for s in docs[aid]),
                        max(s["end_seq"] for s in docs[aid]),
                    ],
                    "score": round(max(s["final"] for s in docs[aid]), 6),
                }
            )
            remaining -= len(text)
        else:
            cut = trim_text(text, remaining)
            if len(cut) >= 250:
                items.append(
                    {
                        "article_id": aid,
                        "text": cut,
                        "seq_range": [
                            min(s["start_seq"] for s in docs[aid]),
                            max(s["end_seq"] for s in docs[aid]),
                        ],
                        "score": round(max(s["final"] for s in docs[aid]), 6),
                        "truncated": True,
                    }
                )
            truncated = True
            break

    total_chars = sum(len(x["text"]) for x in items)
    while items and total_chars + len(items) - 1 > budget:
        excess = total_chars + len(items) - 1 - budget
        last = items[-1]
        if len(last["text"]) - excess >= 250:
            last["text"] = trim_text(last["text"], len(last["text"]) - excess)
            total_chars = sum(len(x["text"]) for x in items)
            break
        items.pop()
        total_chars = sum(len(x["text"]) for x in items)
    assert total_chars + max(0, len(items) - 1) <= budget, f"{qid}: 超预算 {total_chars} > {budget}"

    overlap_pairs = 0
    for aid, segs in docs.items():
        for i in range(len(segs)):
            for j in range(i + 1, len(segs)):
                a, b = segs[i], segs[j]
                if not (a["end_seq"] < b["start_seq"] or a["start_seq"] > b["end_seq"]):
                    overlap_pairs += 1

    exp_tags: list[str] = []
    for c in final:
        for t in (c.get("expanded") or "").split("+"):
            if t and t not in exp_tags:
                exp_tags.append(t)

    diag = {
        "mode": (sel_diag or {}).get("mode", "multi"),
        "n_docs": len(items),
        "n_segments": len(final),
        "total_chars": total_chars,
        "truncated": truncated,
        "overlap_pairs": overlap_pairs,
        "lexical_floor_used": bool((sel_diag or {}).get("lexical_floor_used")),
        "clones_folded": int((sel_diag or {}).get("clones_folded", 0)),
        "jev_pruned": 0,
        "expanded": sorted(exp_tags),
    }
    return items, diag


# --------------------------------------------------------------------------- #
# 离线指标
# --------------------------------------------------------------------------- #
def evaluate(rows: list[dict], qs: list[dict]) -> dict:
    qmap = {q["qid"]: q for q in qs}
    n = len(rows)
    hits = all_hits = recalls = 0.0
    chars = segs = uniq = 0.0
    diags = []
    for r in rows:
        gold = qmap[r["qid"]]["article_ids"]
        ids = [x["article_id"] for x in r["items"]]
        hits += 1.0 if (set(ids) & set(gold)) else 0.0
        all_hits += retrieval_hit(ids, gold)
        recalls += retrieval_recall(ids, gold)
        chars += sum(len(x["text"]) for x in r["items"])
        segs += r.get("n_segments", len(r["items"]))
        uniq += len(set(ids))
        diags.append({"qid": r["qid"], **r.get("diag", {})})
    return {
        "n": n,
        "hit@10": round(hits / n, 4),
        "all_hit@10": round(all_hits / n, 4),
        "retrieval_recall": round(recalls / n, 4),
        "avg_segments": round(segs / n, 2),
        "avg_chars": round(chars / n, 1),
        "avg_unique_articles": round(uniq / n, 2),
        "diag": diags,
    }


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["slices", "full"], default="full")
    ap.add_argument("--budget", type=int, default=None,
                    help="总字符硬上限；默认 v4.4 为 13000，其余为 8500")
    ap.add_argument("--depth-top", type=int, default=0,
                    help="保留兼容参数（金字塔深度已内置到 Top-3）")
    ap.add_argument("--merge-budget", type=int, default=900,
                    help="Rank 4..10 小父片向上合并的总字符预算；0=关闭")
    ap.add_argument("--max-docs", type=int, default=10,
                    help="最多组装的独立文章数（默认 10，含第 10 槽词法保底位）")
    ap.add_argument("--cap-mode", choices=["one", "two"], default="one")
    ap.add_argument("--merge-min", type=int, default=600,
                    help="向上合并的目标下限（字）")
    ap.add_argument("--short-article-max", type=int, default=0,
                    help="短文整篇豁免阈值（字）；0=关闭，800=v4.2 规则 1")
    ap.add_argument("--merge-root-intro", action="store_true",
                    help="长文首片 <220 字 __root__ 导语前置并入第一片 H2")
    ap.add_argument("--reuse-slices", default="",
                    help="直接复用已有切片 jsonl（Stage 1 单变量隔离用，不改写原切片）")
    ap.add_argument("--slices-out", default=str(SLICES_PATH))
    ap.add_argument("--emb-prefix", default=str(CACHE / "emb_v4_slice"))
    ap.add_argument("--rerank-cache", default="")
    ap.add_argument("--rerank-fallback", default="")
    ap.add_argument("--intra-rerank-cache", default="",
                    help="v4.4 绕过 100 池的文内全切片补分缓存")
    ap.add_argument("--ctx-out", default="")
    ap.add_argument("--metrics-out", default="")
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--rerank-workers", type=int, default=6)
    ap.add_argument("--skip-api-test", action="store_true")
    ap.add_argument("--qids-file", default="", help="指定题目 qid 文件（每行 qid 或 jsonl），留空跑 probe60")
    ap.add_argument("--use-jev", action="store_true", help="启用 JEV 对 Top-N 长段做段落级软剪枝")
    ap.add_argument("--jev-top", type=int, default=5, help="JEV 剪枝作用的头部文档篇数")
    ap.add_argument("--jev-model", default="jev-latest", help="JEV 模型名")
    ap.add_argument("--editor-ortho", action="store_true", help="正交编辑器轴冲突降权")
    ap.add_argument("--step-a-trim", action="store_true", help="Step A 超 1750 时裁剪补入 + 同 H2 同分保序")
    ap.add_argument("--tight-reserve", action="store_true", help="Rank 1/2 logit 紧咬时给 Rank 2 留白 550 字")
    ap.add_argument("--twin-split", action="store_true", help="同名双胞胎配额平分")
    ap.add_argument("--rank45-expand", action="store_true", help="富余 headroom 优先补 Rank 4..5 高分次片")
    ap.add_argument("--v43", action="store_true", help="一键开启上述全部 5 个 R29 开关")
    ap.add_argument("--v44", action="store_true", help="开启 v4.4 模式（3 条软降权+克隆折叠+Top10文内补片+13K装配）")
    args = ap.parse_args()
    if args.v44:
        args.editor_ortho = True
        args.step_a_trim = True
        args.use_jev = False
        args.tight_reserve = False
        args.twin_split = False
        args.rank45_expand = False
        if args.budget is None:
            args.budget = 13000
        if not args.reuse_slices and SLICES_PATH.exists():
            args.reuse_slices = str(SLICES_PATH)
        if not args.rerank_cache:
            v41_rc = CACHE / "rerank_v4_1_p60.jsonl"
            args.rerank_cache = str(v41_rc if v41_rc.exists() else RERANK_CACHE)
        if not args.rerank_fallback and RERANK_CACHE.exists():
            args.rerank_fallback = str(RERANK_CACHE)
        if not args.intra_rerank_cache:
            args.intra_rerank_cache = str(CACHE / "rerank_v4_4_intra_p60.jsonl")
        if not args.ctx_out:
            args.ctx_out = str(CACHE / "ctx_v4_4_p60.jsonl")
        if not args.metrics_out:
            args.metrics_out = str(CACHE / "v4_4_metrics_p60.json")
    else:
        if args.v43:
            args.editor_ortho = True
            args.step_a_trim = True
            args.tight_reserve = True
            args.twin_split = True
            args.rank45_expand = True
        if args.budget is None:
            args.budget = MAX_TOTAL_CHARS
        if not args.rerank_cache:
            args.rerank_cache = str(RERANK_CACHE)
        if not args.ctx_out:
            args.ctx_out = str(CTX_PATH)
        if not args.metrics_out:
            args.metrics_out = str(METRICS_PATH)

    slices_out = Path(args.slices_out)
    emb_prefix = Path(args.emb_prefix)
    rerank_cache_path = Path(args.rerank_cache)
    rerank_fallback_path = Path(args.rerank_fallback) if args.rerank_fallback else None
    intra_rerank_cache_path = Path(args.intra_rerank_cache) if args.intra_rerank_cache else None
    ctx_out = Path(args.ctx_out)
    metrics_out = Path(args.metrics_out)

    t0 = time.time()
    kb = load_kb_meta()
    doctype = load_doctype()
    glossary = load_glossary()
    print(
        f"[load] KB={len(kb)} | doctype={len(doctype)} | "
        f"产品线={len(glossary['product_lines'])} | 核心词={len(glossary['terms'])} | "
        f"第三方={len(glossary['third_party'])}",
        flush=True,
    )

    chunks = [json.loads(l) for l in V3_CHUNKS_PATH.open(encoding="utf-8") if l.strip()]
    print(f"[load] v3 chunks={len(chunks)}", flush=True)
    if args.reuse_slices:
        reuse_p = Path(args.reuse_slices)
        slices = [json.loads(l) for l in reuse_p.open(encoding="utf-8") if l.strip()]
        art_slices: dict[str, list[int]] = defaultdict(list)
        chunk_to_slice: dict[tuple[str, int], int] = {}
        for s in slices:
            art_slices[s["article_id"]].append(s["slice_id"])
            for seq in s["seqs"]:
                chunk_to_slice[(s["article_id"], seq)] = s["slice_id"]
        l0_to_slice = [chunk_to_slice[(c["article_id"], c["seq"])] for c in chunks]
        stat = Counter()
        print(f"[slices] 复用 {reuse_p} ({len(slices)} 片)", flush=True)
    else:
        slices, l0_to_slice, art_slices, stat = build_slices(
            chunks, kb, doctype,
            short_article_max=args.short_article_max,
            merge_root_intro=args.merge_root_intro,
        )
        slices_out.parent.mkdir(parents=True, exist_ok=True)
        with slices_out.open("w", encoding="utf-8") as fh:
            for s in slices:
                fh.write(json.dumps(s, ensure_ascii=False) + "\n")
        print(f"→ {slices_out}", flush=True)

    lens = [len(s["text"]) for s in slices]
    body_lens = [s["chars"] for s in slices]
    print(
        f"[slices] {len(slices)} 片 | 篇均 {len(slices)/len(art_slices):.1f} | "
        f"text mean={np.mean(lens):.0f} p50={np.median(lens):.0f} max={max(lens)} | "
        f"body mean={np.mean(body_lens):.0f} p50={np.median(body_lens):.0f}",
        flush=True,
    )
    print(f"[slices] 条件分布 {dict(stat)} | 覆盖文章 {len(art_slices)}/{len(kb)}", flush=True)
    print(
        f"[slices] 区间自检 overlap={sum(1 for a in art_slices for i in range(len(art_slices[a])) for j in range(i+1,len(art_slices[a])) if not (slices[art_slices[a][i]]['end_seq'] < slices[art_slices[a][j]]['start_seq'] or slices[art_slices[a][i]]['start_seq'] > slices[art_slices[a][j]]['end_seq']))}",
        flush=True,
    )

    if args.stage == "slices":
        return

    sf_key, sf_base = load_sf_config()
    if not args.skip_api_test:
        test_sf_connectivity(sf_key, sf_base)

    if args.qids_file:
        qf = Path(args.qids_file)
        if not qf.is_absolute():
            qf = ROOT / qf
        keep_qids: list[str] = []
        for line in qf.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            keep_qids.append(json.loads(s)["qid"] if s.startswith("{") else s)
        ew = [json.loads(l) for l in (RAW / "wixqa_expertwritten.jsonl").open(encoding="utf-8") if l.strip()]
        by_qid = {f"expertwritten-{i:04d}": {**row, "qid": f"expertwritten-{i:04d}"} for i, row in enumerate(ew)}
        missing_q = [q for q in keep_qids if q not in by_qid]
        if missing_q:
            raise SystemExit(f"qids-file 有 {len(missing_q)} 个无效 qid: {missing_q[:3]}")
        qs = [by_qid[q] for q in keep_qids]
        # 从 ab_v3_qexp_p60 与 runs/17 补词只读加载，绝不覆写 p60 缓存
        qexp = {}
        p60_qexp = CACHE / "ab_v3_qexp_p60.jsonl"
        if p60_qexp.exists():
            for l in p60_qexp.open(encoding="utf-8"):
                if l.strip():
                    r = json.loads(l)
                    if r.get("expanded"):
                        qexp[r["qid"]] = r
        if TERMS17_PATH.exists():
            for l in TERMS17_PATH.open(encoding="utf-8"):
                if l.strip():
                    r = json.loads(l)
                    qexp.setdefault(r["qid"], {"qid": r["qid"], "terms": r.get("terms") or [], "expanded": r.get("expanded") or r.get("question", "")})
        for q in qs:
            qexp.setdefault(q["qid"], {"qid": q["qid"], "terms": [], "expanded": q["question"]})
        print(f"[qids] 从 {qf.name} 加载 {len(qs)} 题 | 补词就绪 {sum(1 for q in qs if q['qid'] in qexp)}/{len(qs)}", flush=True)
    else:
        qs = load_probe60()
        qexp = prepare_qexp(qs)
    qvec = load_query_vectors(qs, sf_key, sf_base)
    terms16 = load_terms16()

    # 向量
    V0 = build_or_load_embeddings(
        [c["text"] for c in chunks], CACHE / "emb_v3_A_l0", sf_key, sf_base, args.batch, args.workers
    )
    Vs = build_or_load_embeddings(
        [s["text"] for s in slices], emb_prefix, sf_key, sf_base, args.batch, args.workers
    )
    skel_ids, skel_texts = build_skeletons(list(art_slices), chunks, kb)
    Vk = build_or_load_embeddings(
        skel_texts, CACHE / "emb_v4_skel", sf_key, sf_base, args.batch, args.workers
    )
    print(f"[embed] L0={V0.shape} | slice={Vs.shape} | skeleton={Vk.shape}", flush=True)

    # BM25
    bm_article = ArticleBM25.load()
    t_bm = time.time()
    bm_slice = ChunkBM25([s["text"] for s in slices])
    print(f"[bm25] 整篇={bm_article.N} | 父片={bm_slice.N} | 建索引 {time.time()-t_bm:.1f}s", flush=True)

    # 检索池
    cands_by_q: dict[str, list[dict]] = {}
    pool_diag: dict[str, dict] = {}
    exp_diag: dict[str, dict] = {}
    for n, q in enumerate(qs, 1):
        qid = q["qid"]
        ge = qexp_with_guard(
            qid,
            q["question"],
            qexp[qid]["terms"],
            qexp[qid]["expanded"],
            terms16,
            glossary,
        )
        exp_diag[qid] = ge
        cands, diag = choose_candidates(
            qvec[q["question"]],
            V0,
            Vs,
            Vk,
            l0_to_slice,
            slices,
            art_slices,
            skel_ids,
            bm_article,
            bm_slice,
            ge["expanded"],
        )
        cands_by_q[qid] = cands
        pool_diag[qid] = diag
        if n % 10 == 0 or n == len(qs):
            print(f"  [retrieve] {n}/{len(qs)}", flush=True)

    print(
        f"[pool] 平均 {np.mean([len(v) for v in cands_by_q.values()]):.1f} 候选 "
        f"(min={min(len(v) for v in cands_by_q.values())}, max={max(len(v) for v in cands_by_q.values())})",
        flush=True,
    )

    scores_map, n_ran = run_rerank(
        qs, cands_by_q, sf_key, sf_base, args.rerank_workers,
        rerank_cache_path=rerank_cache_path,
        rerank_fallback_path=rerank_fallback_path,
    )
    print(f"[rerank] 完成 {len(scores_map)} 题（新跑 {n_ran}）", flush=True)

    art_all_map = {
        aid: sorted([slices[sid] for sid in sids], key=lambda x: (x["start_seq"], x["end_seq"]))
        for aid, sids in art_slices.items()
    }

    rows: list[dict] = []
    if args.v44:
        picked_by_q: dict[str, list[dict]] = {}
        sel_diags: dict[str, dict] = {}
        for q in qs:
            qid = q["qid"]
            p_recs, s_diag = select_top_articles_v44(
                qid, q["question"], cands_by_q[qid], scores_map[qid],
                kb, glossary, art_all_map, max_docs=args.max_docs,
            )
            picked_by_q[qid] = p_recs
            sel_diags[qid] = s_diag

        full_scores_by_q, n_intra = run_intra_rerank(
            qs, picked_by_q, art_all_map, cands_by_q, scores_map,
            sf_key, sf_base, workers=args.rerank_workers,
            cache_path=intra_rerank_cache_path or (CACHE / "rerank_v4_4_intra_p60.jsonl"),
        )
        print(f"[intra-rerank] 完成 {len(full_scores_by_q)} 题（新补算 {n_intra} 题）", flush=True)
        for q in qs:
            qid = q["qid"]
            items, diag = assemble_v44_docs(
                qid, q["question"], picked_by_q[qid], full_scores_by_q[qid],
                kb, art_all_map, budget=args.budget, sel_diag=sel_diags[qid],
            )
            diag.update(pool_diag[qid])
            diag["dropped_terms"] = exp_diag[qid]["dropped_terms"]
            diag["glossary_extra"] = exp_diag[qid]["glossary_extra"]
            rows.append(
                {
                    "qid": qid,
                    "items": items,
                    "contexts": [x["text"] for x in items],
                    "n_segments": diag["n_segments"],
                    "diag": diag,
                }
            )
    else:
        for q in qs:
            qid = q["qid"]
            items, diag = assemble_v4(
                qid, q["question"], cands_by_q[qid], scores_map[qid], kb, glossary,
                args.budget, args.depth_top, args.merge_budget, args.max_docs, slices,
                args.cap_mode, args.merge_min, art_all_map=art_all_map,
                editor_ortho=args.editor_ortho,
                step_a_trim=args.step_a_trim,
                tight_reserve=args.tight_reserve,
                twin_split=args.twin_split,
                rank45_expand=args.rank45_expand,
                use_jev=args.use_jev,
                jev_top=args.jev_top,
                jev_model=args.jev_model,
            )
            diag.update(pool_diag[qid])
            diag["dropped_terms"] = exp_diag[qid]["dropped_terms"]
            diag["glossary_extra"] = exp_diag[qid]["glossary_extra"]
            rows.append(
                {
                    "qid": qid,
                    "items": items,
                    "contexts": [x["text"] for x in items],
                    "n_segments": diag["n_segments"],
                    "diag": diag,
                }
            )

    ctx_out.parent.mkdir(parents=True, exist_ok=True)
    with ctx_out.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    metrics = evaluate(rows, qs)
    summary = {
        "probe": Path(args.qids_file).stem if args.qids_file else "probe60",
        "budget": args.budget,
        "v44": args.v44,
        "use_jev": args.use_jev,
        "chunks_source": V3_CHUNKS_PATH.name,
        "slices_source": str(args.reuse_slices or slices_out.name),
        "short_article_max": args.short_article_max,
        "merge_root_intro": args.merge_root_intro,
        "v43_switches": {
            "editor_ortho": args.editor_ortho,
            "step_a_trim": args.step_a_trim,
            "tight_reserve": args.tight_reserve,
            "twin_split": args.twin_split,
            "rank45_expand": args.rank45_expand,
        },
        "slices": {
            "n": len(slices),
            "n_articles": len(art_slices),
            "mean_text_chars": round(float(np.mean(lens)), 1),
            "mean_body_chars": round(float(np.mean(body_lens)), 1),
            "condition": dict(stat),
        },
        "rerank_cache": rerank_cache_path.name,
        "intra_rerank_cache": intra_rerank_cache_path.name if args.v44 and intra_rerank_cache_path else None,
        "metrics": {k: v for k, v in metrics.items() if k != "diag"},
        "diag": metrics["diag"],
        "exp_guard": exp_diag,
    }
    metrics_out.parent.mkdir(parents=True, exist_ok=True)
    metrics_out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== probe60 离线汇总 ===", flush=True)
    for k in ("hit@10", "all_hit@10", "retrieval_recall", "avg_segments", "avg_chars", "avg_unique_articles"):
        print(f"{k:>20}: {metrics[k]}", flush=True)
    print(f"  条件分布: {dict(stat)}", flush=True)
    print(f"  超预算题数: {sum(1 for d in metrics['diag'] if d.get('total_chars', 0) > args.budget)}", flush=True)
    print(f"  重叠段题数: {sum(1 for d in metrics['diag'] if d.get('overlap_pairs', 0) > 0)}", flush=True)
    print(f"→ {ctx_out}\n→ {metrics_out}\n耗时 {(time.time()-t0)/60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
