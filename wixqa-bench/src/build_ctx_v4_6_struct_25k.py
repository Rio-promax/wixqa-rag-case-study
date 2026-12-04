"""R37 离线上下文：v4.4 Top-10 冻结切片 + 文档目录/显式起止边界 + Top-1~5 放开全文 + 25K 硬封顶（无金标泄漏）。

输入（只读）：
  data/cache/ctx_v4_4_p60.jsonl   冻结 L1 重排 Top-10 顺序与原切片
  data/raw/wix_kb_corpus.jsonl    按 article_id 取 KB 完整原文
  runs/index/probe60.jsonl        60 题探针顺序校验
  data/raw/wixqa_expertwritten.jsonl  仅用于文末离线关卡指标统计，绝不参与任何预算/扩展逻辑

规则：
  1. 保持 Top-10 与 v4.4 的 article_id 顺序逐位一致（绝不删减、不追加 Doc 11+）；
  2. 在 Doc 1 文本最前方拼入 10 行候选文档目录（=== Candidate Documents ===）；
     每篇正文统一用 [Doc i] {title}\n{body}\n[/Doc i] 包裹（替代原 \n---\n）；
  3. 仅依赖无标签规则：Top-1~5（索引 0..4）优先扩充，再尝试排名 6-10 中全文 <= 2,500 字的短文；
     单篇正文上限 12,000 字；总有效字符 sum(len(text)) + n_docs - 1 <= 25,000（结构化开销在 25K 内消化）。

输出：data/cache/ctx_v4_6_struct_25k_p60.jsonl（新文件，不覆盖任何既有缓存）

用法：
  .venv312/Scripts/python.exe src/build_ctx_v4_6_struct_25k.py
"""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from metrics import retrieval_hit, retrieval_recall  # noqa: E402

CTX_V44 = ROOT / "data" / "cache" / "ctx_v4_4_p60.jsonl"
KB_PATH = ROOT / "data" / "raw" / "wix_kb_corpus.jsonl"
EW_PATH = ROOT / "data" / "raw" / "wixqa_expertwritten.jsonl"
PROBE_PATH = ROOT / "runs" / "index" / "probe60.jsonl"
OUT_PATH = ROOT / "data" / "cache" / "ctx_v4_6_struct_25k_p60.jsonl"

BUDGET = 25_000
SINGLE_CAP = 12_000
SHORT_ARTICLE_MAX = 2_500
MIN_GAIN = 200

_HEADER_RE = re.compile(r"^\[Doc\s+\d+\]\s*([^\n]*)\n", re.DOTALL)


def load_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def load_kb() -> dict[str, dict]:
    kb: dict[str, dict] = {}
    with KB_PATH.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            aid = str(r["id"])
            body = (r.get("contents") or "").strip()
            title = (r.get("title") or "").strip()
            if title and body.startswith(title):
                body = body[len(title):].lstrip("\n")
            kb[aid] = {"title": title, "body": body.strip()}
    return kb


def strip_v44_slice(raw_text: str) -> tuple[str, str]:
    """剥离 v4.4 原切片的 [Doc i] header 与末尾 --- 分隔符，返回 (header_title, clean_body)。"""
    header_title = ""
    s = raw_text
    m = _HEADER_RE.match(s)
    if m:
        header_title = m.group(1).strip()
        s = s[m.end():]
    if s.endswith("\n---\n"):
        s = s[:-5]
    elif s.endswith("\n---"):
        s = s[:-4]
    elif s.endswith("\n"):
        s = s[:-1]
    return header_title, s.strip()


def trim_body(text: str, limit: int) -> str:
    """按句末/段末落刀，保证不超 limit。"""
    if limit <= 0:
        return ""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    floor = int(limit * 0.6)
    best = max(cut.rfind(". "), cut.rfind(".\n"), cut.rfind("? "), cut.rfind("! "), cut.rfind("\n"))
    if best >= floor:
        cut = cut[: best + 1]
    return cut.rstrip()


def build_overview(titles: list[str]) -> str:
    lines = ["=== Candidate Documents ==="]
    for i, t in enumerate(titles, 1):
        lines.append(f"[Doc {i}] {t}")
    lines.append("===========================\n")
    return "\n".join(lines)


def render_doc(idx: int, title: str, body: str, overview: str = "") -> str:
    head = overview if idx == 0 else ""
    return f"{head}[Doc {idx + 1}] {title}\n{body}\n[/Doc {idx + 1}]"


def effective_chars(texts: list[str]) -> int:
    return sum(len(t) for t in texts) + max(0, len(texts) - 1)


def main() -> None:
    kb = load_kb()
    v44 = load_jsonl(CTX_V44)
    ew = load_jsonl(EW_PATH)
    ew_by_qid = {f"expertwritten-{i:04d}": r for i, r in enumerate(ew)}
    probe_qids = [r["qid"] for r in load_jsonl(PROBE_PATH)]
    assert len(v44) == 60 and len(probe_qids) == 60
    assert [r["qid"] for r in v44] == probe_qids, "v4.4 qid 顺序与 probe60 不一致"

    out_rows: list[dict] = []
    stats: dict[str, list] = {
        "expanded": [], "partial": [], "fallback": [],
        "chars": [], "eff_chars": [], "overview_chars": [],
        "gold_chars": [], "hit": [], "recall": [],
        "b_coverage": [], "b_v44_coverage": [], "overlap": [],
    }
    v44_map = {r["qid"]: r for r in v44}

    for row in v44:
        qid = row["qid"]
        items = copy.deepcopy(row.get("items") or [])
        assert 1 <= len(items) <= 10, f"{qid}: v4.4 文档数异常 {len(items)}"
        n_docs = len(items)

        titles: list[str] = []
        base_bodies: list[str] = []
        for it in items:
            aid = it["article_id"]
            htitle, body_part = strip_v44_slice(it["text"])
            kb_title = (kb.get(aid) or {}).get("title", "")
            titles.append(kb_title or htitle)
            base_bodies.append(body_part)

        overview = build_overview(titles)
        texts = [
            render_doc(idx, titles[idx], base_bodies[idx], overview if idx == 0 else "")
            for idx in range(n_docs)
        ]
        base_eff = effective_chars(texts)
        assert base_eff <= BUDGET, f"{qid}: 基线结构化后已超预算 {base_eff}"

        # 无任何金标泄漏：仅按无标签排名规则扩充
        # Top-1~5 优先扩充，随后尝试排名 6-10 全文 <= 2,500 字的短文
        order = list(range(min(5, n_docs))) + [
            i for i in range(5, n_docs)
            if 0 < len(kb.get(items[i]["article_id"], {}).get("body", "")) <= SHORT_ARTICLE_MAX
        ]

        for idx in order:
            aid = items[idx]["article_id"]
            rec = kb.get(aid)
            if not rec or not rec["body"]:
                continue
            ov_prefix = overview if idx == 0 else ""
            full = trim_body(rec["body"], SINGLE_CAP)
            old_text = texts[idx]
            if len(full) <= len(base_bodies[idx]) + MIN_GAIN:
                continue
            new_text = render_doc(idx, titles[idx], full, ov_prefix)
            if len(new_text) <= len(old_text) + MIN_GAIN:
                continue
            other = sum(len(t) for j, t in enumerate(texts) if j != idx)
            allowance = BUDGET - (other + n_docs - 1) - len(render_doc(idx, titles[idx], "", ov_prefix))
            if len(new_text) + other + n_docs - 1 <= BUDGET:
                texts[idx] = new_text
                stats["expanded"].append((qid, idx + 1, len(old_text), len(new_text)))
            elif allowance >= len(base_bodies[idx]) + MIN_GAIN:
                partial = trim_body(full, allowance)
                cand = render_doc(idx, titles[idx], partial, ov_prefix)
                if len(cand) > len(old_text) + MIN_GAIN:
                    texts[idx] = cand
                    stats["partial"].append((qid, idx + 1, len(old_text), len(cand)))
                else:
                    stats["fallback"].append((qid, idx + 1, "partial-too-small"))
            else:
                stats["fallback"].append((qid, idx + 1, "budget"))

        # 严格校验边界格式与无重复前缀
        assert texts[0].startswith("=== Candidate Documents ===\n[Doc 1] "), f"{qid}: texts[0] 开头格式异常"
        assert texts[0].endswith("[/Doc 1]"), f"{qid}: texts[0] 结尾格式异常"
        sep = "===========================\n"
        assert sep in texts[0], f"{qid}: texts[0] 缺少目录分隔线"
        body_after_ov = texts[0].split(sep, 1)[1]
        assert body_after_ov.startswith("[Doc 1] ") and body_after_ov.count("[Doc 1] ") == 1, f"{qid}: texts[0] 正文出现重复 [Doc 1] 前缀"
        for idx, t in enumerate(texts):
            if idx > 0:
                assert t.startswith(f"[Doc {idx + 1}] ") and t.endswith(f"[/Doc {idx + 1}]"), f"{qid}: Doc {idx + 1} 边界异常"

        for it, t in zip(items, texts):
            it["text"] = t
        new_total = sum(len(t) for t in texts)
        new_eff = effective_chars(texts)
        assert new_eff <= BUDGET, f"{qid}: 超预算 {new_eff}"

        ov = 0
        by_art: dict[str, list] = {}
        for it in items:
            sr = it.get("seq_range")
            if sr:
                by_art.setdefault(it["article_id"], []).append(tuple(sr))
        for segs in by_art.values():
            for a in range(len(segs)):
                for b in range(a + 1, len(segs)):
                    if not (segs[a][1] < segs[b][0] or segs[a][0] > segs[b][1]):
                        ov += 1

        # ---------- 仅以下指标统计区读取 ew_by_qid 金标 ----------
        gids = set(ew_by_qid[qid]["article_ids"])
        ids = [it["article_id"] for it in items]
        assert ids == [x["article_id"] for x in v44_map[qid]["items"]], f"{qid}: article_id 顺序与 v4.4 不一致"
        hit = int(retrieval_hit(ids, list(gids)))
        stats["hit"].append(hit)
        stats["recall"].append(retrieval_recall(ids, list(gids)))
        stats["chars"].append(new_total)
        stats["eff_chars"].append(new_eff)
        stats["overview_chars"].append(len(overview))
        stats["gold_chars"].append(sum(len(t) for it, t in zip(items, texts) if it["article_id"] in gids))
        stats["overlap"].append(ov)

        b_docs = [
            it["article_id"] for it in items
            if it["article_id"] in gids and 0 < len(kb.get(it["article_id"], {}).get("body", "")) <= SHORT_ARTICLE_MAX
        ]
        if b_docs:
            bmap = {it["article_id"]: it["text"] for it in items}
            v44map = {it["article_id"]: it["text"] for it in v44_map[qid]["items"]}
            stats["b_coverage"].append(int(all(len(kb[aid]["body"]) <= len(bmap[aid]) + 5 for aid in b_docs)))
            stats["b_v44_coverage"].append(int(all(
                aid in v44map and len(kb[aid]["body"]) <= len(v44map[aid]) + 5 for aid in b_docs
            )))

        diag = dict(row.get("diag") or {})
        diag.update({
            "v46_total_chars": new_total,
            "v46_effective_chars": new_eff,
            "v46_budget": BUDGET,
            "v46_overview_chars": len(overview),
            "v44_effective_chars": sum(len(x["text"]) for x in v44_map[qid]["items"]) + max(0, n_docs - 1),
            "v46_expanded_docs": sorted({idx + 1 for q, idx, *_ in stats["expanded"] if q == qid}),
            "v46_partial_docs": sorted({idx + 1 for q, idx, *_ in stats["partial"] if q == qid}),
        })
        out_rows.append({
            "qid": qid,
            "items": items,
            "contexts": texts,
            "n_segments": len(items),
            "diag": diag,
        })

    # ---------- 离线关卡 ----------
    n = len(out_rows)
    hits = sum(stats["hit"])
    avg_chars = sum(stats["chars"]) / n
    avg_gold = sum(stats["gold_chars"]) / n
    avg_ov = sum(stats["overview_chars"]) / n
    max_eff = max(stats["eff_chars"])
    over_budget = sum(1 for x in stats["eff_chars"] if x > BUDGET)
    bc = sum(stats["b_coverage"])
    bv = sum(stats["b_v44_coverage"])
    bq = len(stats["b_coverage"])
    bdocs = sum(
        1 for r in out_rows for it in r["items"]
        if it["article_id"] in set(ew_by_qid[r["qid"]]["article_ids"])
        and 0 < len(kb.get(it["article_id"], {}).get("body", "")) <= SHORT_ARTICLE_MAX
    )

    print("=== R37 离线关卡 ctx_v4_6_struct_25k_p60 ===")
    print(f"[{'PASS' if n == 60 else 'FAIL'}] n == 60: {n}")
    print(f"[{'PASS' if hits == 52 else 'FAIL'}] all_hit == 52/60: {hits}/60 (article_id 与 v4.4 逐位相同)")
    print(f"[{'PASS' if over_budget == 0 else 'FAIL'}] 全部 total_chars+n_docs-1 <= {BUDGET}: 超预算 {over_budget} 题, max={max_eff}")
    print(f"[{'PASS' if max(stats['overlap']) == 0 else 'FAIL'}] 同篇区间重叠 == 0: max={max(stats['overlap'])}")
    print(f"avg_total_chars    = {avg_chars:,.1f} (v4.4 11,270.9 / R36 23,060.0)")
    print(f"avg_overview_chars = {avg_ov:,.1f}")
    print(f"avg_gold_chars     = {avg_gold:,.1f} (v4.4 1,725.5 / R36 4,409.9)")
    print(f"avg_ret_recall     = {sum(stats['recall'])/n:.4f}")
    print(f"B 类（金标短文<=2500字且进 v4.4 Top-10）{bq} 题 / 涉及 {bdocs} 篇金标短文："
          f"题级金标全文覆盖 v4.4 {bv}/{bq} ({bv/bq:.1%}) -> R37 {bc}/{bq} ({bc/bq:.1%})")
    print(f"扩充统计: full {len(stats['expanded'])} 篇, partial {len(stats['partial'])} 篇, fallback {len(stats['fallback'])} 篇")
    print("texts[0] 格式抽检(q0):", repr(out_rows[0]["contexts"][0][:120]), "...", repr(out_rows[0]["contexts"][0][-30:]))

    if not (n == 60 and hits == 52 and over_budget == 0 and max(stats["overlap"]) == 0):
        raise SystemExit("[FAIL] 离线硬关卡未通过，禁止开跑 E2E")

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as fh:
        for r in out_rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"-> {OUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
