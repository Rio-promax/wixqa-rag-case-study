"""R46 · v4.7-compact-struct 离线上下文（holdout80；规则与 R38 Arm B 完全一致，无金标泄漏）。

输入（只读）：
  data/cache/ctx_v4_4_holdout80.jsonl 冻结 L1 重排 Top-10 顺序与原切片
  data/raw/wix_kb_corpus.jsonl        按 article_id 取 KB 完整原文
  data/cache/doctype_deepseek.jsonl   6,221 篇文档类型先验（0 Token 离线资产）
  runs/index/holdout80.jsonl          80 题题集顺序校验
  data/raw/wixqa_expertwritten.jsonl  仅用于文末离线关卡指标统计，绝不参与任何预算/扩展逻辑

核心规则（无任何金标泄漏）：
  1. 保持 Top-10 与 v4.4 的 article_id 集合一致（all_hit 与 Arm A 逐题一致）；在 Top-10 内对 overview 做轻度软降权
     OVERVIEW_PENALTY = 0.03（adj_score = score - 0.03，同分保持原序）；
  2. 文档类型差异化放开：
     - RESTRICTED_DOCTYPES = {"marketing"} 不放开全文，保持 v4.4 原切片；
     - overview 允许扩充但软封顶 OVERVIEW_CAP = 3,800；
     - howto / troubleshoot / policy / reference 保持单篇上限 SINGLE_CAP = 8,000；
  3. 三轮均衡配额 + 收紧排名放开范围：
     - Pass 1：对 Top-1~3（索引 0..2）中允许扩充的文档均分当前可用增量，防止 Doc 1 独吞；
     - Pass 2：对排名 4..10（索引 3..9）中全文 <= 2,500 字且允许扩充的短文在剩余正文预算内扩充；
     - Pass 3：若仍有剩余正文预算，按索引 0 -> 2 顺序把 Top-1~3 回补至各自上限；
  4. 正文预算与显式结构化预算分离：
     - 纯正文总预算 BODY_BUDGET = 20,000（仅计算 sum(len(body))）；
     - 顶部 === Candidate Documents === 目录与 [Doc i]...[/Doc i] 边界在正文预算外单列；
     - 同时硬校验 effective_chars = sum(len(text)) + n_docs - 1 <= 22,000（避开 metrics.py [:24000] 截断）。

输出：data/cache/ctx_v4_7_compact_struct_holdout80.jsonl（新文件，不覆盖任何既有缓存）

用法：
  .venv312/Scripts/python.exe src/build_ctx_v4_7_compact_struct_holdout80.py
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

CTX_V44 = ROOT / "data" / "cache" / "ctx_v4_4_holdout80.jsonl"
KB_PATH = ROOT / "data" / "raw" / "wix_kb_corpus.jsonl"
DOCTYPE_PATH = ROOT / "data" / "cache" / "doctype_deepseek.jsonl"
EW_PATH = ROOT / "data" / "raw" / "wixqa_expertwritten.jsonl"
PROBE_PATH = ROOT / "runs" / "index" / "holdout80.jsonl"
OUT_PATH = ROOT / "data" / "cache" / "ctx_v4_7_compact_struct_holdout80.jsonl"

BODY_BUDGET = 20_000
MAX_EFFECTIVE_CHARS = 22_000
SINGLE_CAP = 8_000
OVERVIEW_CAP = 3_800
OVERVIEW_PENALTY = 0.03
SHORT_ARTICLE_MAX = 2_500
MIN_GAIN = 200

RESTRICTED_DOCTYPES = {"marketing"}
ALLOWED_DOCTYPES = {"howto", "troubleshoot", "policy", "reference", "overview"}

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


def load_doctypes() -> dict[str, str]:
    dt: dict[str, str] = {}
    with DOCTYPE_PATH.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            dt[str(r["article_id"])] = str(r.get("label") or "").strip()
    return dt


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
    doctypes = load_doctypes()
    v44 = load_jsonl(CTX_V44)
    ew = load_jsonl(EW_PATH)
    ew_by_qid = {f"expertwritten-{i:04d}": r for i, r in enumerate(ew)}
    probe_qids = [r["qid"] for r in load_jsonl(PROBE_PATH)]
    assert len(v44) == 80 and len(probe_qids) == 80
    assert [r["qid"] for r in v44] == probe_qids, "v4.4 qid 顺序与 holdout80 不一致"

    out_rows: list[dict] = []
    missing_dt = 0
    total_docs = 0
    stats: dict[str, list] = {
        "expanded": [], "partial": [], "fallback": [], "restricted_skip": [],
        "total_chars": [], "eff_chars": [], "body_chars": [], "overview_chars": [],
        "gold_body_chars": [], "hit": [], "recall": [],
        "b_coverage": [], "b_v44_coverage": [], "overlap": [],
    }
    v44_map = {r["qid"]: r for r in v44}

    for row in v44:
        qid = row["qid"]
        items = copy.deepcopy(row.get("items") or [])
        assert 1 <= len(items) <= 10, f"{qid}: v4.4 文档数异常 {len(items)}"
        n_docs = len(items)
        total_docs += n_docs

        # Top-10 内对 overview 做轻度软降权（同分保持原序，不改变 Top-10 集合）
        items = [
            it for _, it in sorted(
                enumerate(items),
                key=lambda pair: (
                    float(pair[1].get("rerank_score") or pair[1].get("score") or 0.0)
                    - (OVERVIEW_PENALTY if doctypes.get(pair[1]["article_id"], "") == "overview" else 0.0),
                    -pair[0],
                ),
                reverse=True,
            )
        ]

        titles: list[str] = []
        bodies: list[str] = []
        doc_dts: list[str] = []
        for it in items:
            aid = it["article_id"]
            htitle, body_part = strip_v44_slice(it["text"])
            kb_title = (kb.get(aid) or {}).get("title", "")
            titles.append(kb_title or htitle)
            bodies.append(body_part)
            dt = doctypes.get(aid, "")
            if not dt:
                missing_dt += 1
            doc_dts.append(dt)

        base_bodies = list(bodies)
        base_body_sum = sum(len(b) for b in bodies)
        assert base_body_sum <= BODY_BUDGET, f"{qid}: 基线纯正文已超预算 {base_body_sum}"

        # 无任何金标泄漏：按无标签文档类型 + 三轮均衡配额扩充
        head_cands: list[int] = []
        short_tail_cands: list[int] = []
        full_cache: dict[int, str] = {}
        for i in range(n_docs):
            dt = doc_dts[i]
            if dt in RESTRICTED_DOCTYPES:
                if i < 3:
                    stats["restricted_skip"].append((qid, i + 1, dt))
                continue
            if dt not in ALLOWED_DOCTYPES:
                continue
            rec = kb.get(items[i]["article_id"])
            if not rec or not rec["body"]:
                continue
            per_doc_cap = OVERVIEW_CAP if dt == "overview" else SINGLE_CAP
            full = trim_body(rec["body"], per_doc_cap)
            if len(full) <= len(base_bodies[i]) + MIN_GAIN:
                continue
            full_cache[i] = full
            if i < 3:
                head_cands.append(i)
            elif i >= 3 and len(rec["body"]) <= SHORT_ARTICLE_MAX:
                short_tail_cands.append(i)

        # Pass 1: Top-1~3 均衡保底（均分当前可用增量，防止 Doc 1 独吞）
        if head_cands:
            avail = BODY_BUDGET - sum(len(b) for b in bodies)
            share = avail // len(head_cands)
            for idx in head_cands:
                target_limit = min(len(full_cache[idx]), len(base_bodies[idx]) + share)
                if target_limit >= len(base_bodies[idx]) + MIN_GAIN:
                    cand = trim_body(full_cache[idx], target_limit)
                    if len(cand) > len(bodies[idx]) + MIN_GAIN:
                        bodies[idx] = cand

        # Pass 2: 排名 4..10 短文（<=2,500 字）在剩余正文预算内扩充
        for idx in short_tail_cands:
            other_body = sum(len(b) for j, b in enumerate(bodies) if j != idx)
            allowance = BODY_BUDGET - other_body
            full = full_cache[idx]
            if len(full) <= allowance:
                bodies[idx] = full
            elif allowance >= len(bodies[idx]) + MIN_GAIN:
                cand = trim_body(full, allowance)
                if len(cand) > len(bodies[idx]) + MIN_GAIN:
                    bodies[idx] = cand

        # Pass 3: Top-1~3 余量回补（若仍有剩余 BODY_BUDGET，按 0 -> 2 补至各自上限）
        for idx in head_cands:
            full = full_cache[idx]
            if len(bodies[idx]) >= len(full):
                continue
            other_body = sum(len(b) for j, b in enumerate(bodies) if j != idx)
            allowance = BODY_BUDGET - other_body
            if len(full) <= allowance:
                bodies[idx] = full
            elif allowance >= len(bodies[idx]) + MIN_GAIN:
                cand = trim_body(full, allowance)
                if len(cand) > len(bodies[idx]) + MIN_GAIN:
                    bodies[idx] = cand

        for idx in head_cands + short_tail_cands:
            old_len = len(base_bodies[idx])
            new_len = len(bodies[idx])
            full_len = len(full_cache[idx])
            if new_len == old_len:
                stats["fallback"].append((qid, idx + 1, "budget"))
            elif new_len >= full_len:
                stats["expanded"].append((qid, idx + 1, old_len, new_len))
            else:
                stats["partial"].append((qid, idx + 1, old_len, new_len))

        overview = build_overview(titles)
        texts = [
            render_doc(idx, titles[idx], bodies[idx], overview if idx == 0 else "")
            for idx in range(n_docs)
        ]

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

        body_total = sum(len(b) for b in bodies)
        new_total = sum(len(t) for t in texts)
        new_eff = effective_chars(texts)
        assert body_total <= BODY_BUDGET, f"{qid}: 正文超预算 {body_total} > {BODY_BUDGET}"
        assert new_eff <= MAX_EFFECTIVE_CHARS, f"{qid}: 总有效字符超限 {new_eff} > {MAX_EFFECTIVE_CHARS}"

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
        v44_ids = [x["article_id"] for x in v44_map[qid]["items"]]
        assert set(ids) == set(v44_ids) and len(ids) == len(v44_ids), f"{qid}: article_id 集合与 v4.4 不一致"
        hit = int(retrieval_hit(ids, list(gids)))
        stats["hit"].append(hit)
        stats["recall"].append(retrieval_recall(ids, list(gids)))
        stats["total_chars"].append(new_total)
        stats["eff_chars"].append(new_eff)
        stats["body_chars"].append(body_total)
        stats["overview_chars"].append(len(overview))
        stats["gold_body_chars"].append(sum(len(b) for it, b in zip(items, bodies) if it["article_id"] in gids))
        stats["overlap"].append(ov)

        b_docs = [
            it["article_id"] for it in items
            if it["article_id"] in gids and 0 < len(kb.get(it["article_id"], {}).get("body", "")) <= SHORT_ARTICLE_MAX
        ]
        if b_docs:
            bmap_body = {it["article_id"]: b for it, b in zip(items, bodies)}
            v44_body_map = {x["article_id"]: strip_v44_slice(x["text"])[1] for x in v44_map[qid]["items"]}
            stats["b_coverage"].append(int(all(len(kb[aid]["body"]) <= len(bmap_body[aid]) + 5 for aid in b_docs)))
            stats["b_v44_coverage"].append(int(all(
                aid in v44_body_map and len(kb[aid]["body"]) <= len(v44_body_map[aid]) + 5 for aid in b_docs
            )))

        diag = dict(row.get("diag") or {})
        diag.update({
            "v47_body_chars": body_total,
            "v47_total_chars": new_total,
            "v47_effective_chars": new_eff,
            "v47_body_budget": BODY_BUDGET,
            "v47_max_effective_chars": MAX_EFFECTIVE_CHARS,
            "v47_overview_chars": len(overview),
            "v47_expanded_docs": sorted({idx for q, idx, *_ in stats["expanded"] if q == qid}),
            "v47_partial_docs": sorted({idx for q, idx, *_ in stats["partial"] if q == qid}),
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
    # 双臂 all_hit 一致性：ew 仅在此离线关卡统计区读取，绝不参与任何扩充/预算逻辑
    v44_hits = sum(
        int(retrieval_hit(
            [x["article_id"] for x in v44_map[r["qid"]]["items"]],
            list(ew_by_qid[r["qid"]]["article_ids"]),
        ))
        for r in out_rows
    )
    avg_total = sum(stats["total_chars"]) / n
    avg_body = sum(stats["body_chars"]) / n
    avg_gold_body = sum(stats["gold_body_chars"]) / n
    avg_ov = sum(stats["overview_chars"]) / n
    max_body = max(stats["body_chars"])
    max_eff = max(stats["eff_chars"])
    over_body = sum(1 for x in stats["body_chars"] if x > BODY_BUDGET)
    over_eff = sum(1 for x in stats["eff_chars"] if x > MAX_EFFECTIVE_CHARS)
    bc = sum(stats["b_coverage"])
    bv = sum(stats["b_v44_coverage"])
    bq = len(stats["b_coverage"])
    bdocs = sum(
        1 for r in out_rows for it in r["items"]
        if it["article_id"] in set(ew_by_qid[r["qid"]]["article_ids"])
        and 0 < len(kb.get(it["article_id"], {}).get("body", "")) <= SHORT_ARTICLE_MAX
    )

    same_hit = hits == v44_hits
    print("=== R46 v4.7 离线关卡 ctx_v4_7_compact_struct_holdout80 ===")
    print(f"[{'PASS' if n == 80 else 'FAIL'}] n == 80: {n}")
    print(f"[{'PASS' if same_hit else 'FAIL'}] 双臂 all_hit 一致: v4.4 {v44_hits}/80 vs v4.7 {hits}/80 (article_id 集合逐题一致，Top-10 内 overview 软降权 {OVERVIEW_PENALTY:.2f})")
    print(f"[{'PASS' if over_body == 0 else 'FAIL'}] 全部 body_chars <= {BODY_BUDGET}: 超预算 {over_body} 题, max={max_body}")
    print(f"[{'PASS' if over_eff == 0 else 'FAIL'}] 全部 effective_chars <= {MAX_EFFECTIVE_CHARS}: 超限 {over_eff} 题, max={max_eff}, 触发 metrics.py 24,000 截断 {over_eff} 题")
    print(f"[{'PASS' if max(stats['overlap']) == 0 else 'FAIL'}] 同篇区间重叠 == 0: max={max(stats['overlap'])}")
    print(f"missing_doctype    = {missing_dt}/{total_docs}")
    print(f"avg_total_chars    = {avg_total:,.1f} (包含目录与边界)")
    print(f"avg_body_chars     = {avg_body:,.1f} (纯正文)")
    print(f"avg_overview_chars = {avg_ov:,.1f}")
    print(f"avg_gold_body      = {avg_gold_body:,.1f} (纯金标正文，含金量 {avg_gold_body / avg_body:.1%})")
    print(f"avg_ret_recall     = {sum(stats['recall'])/n:.4f}")
    if bq:
        print(f"B 类（金标短文<=2500字且进 v4.4 Top-10）{bq} 题 / 涉及 {bdocs} 篇金标短文："
              f"题级金标全文覆盖 v4.4 {bv}/{bq} ({bv/bq:.1%}) -> v4.7 {bc}/{bq} ({bc/bq:.1%})")
    else:
        print("B 类（金标短文<=2500字且进 v4.4 Top-10）0 题，无覆盖率对比")
    print(f"扩充统计: full {len(stats['expanded'])} 篇, partial {len(stats['partial'])} 篇, "
          f"fallback {len(stats['fallback'])} 篇, Top-1~3 受限 doctype 跳过 {len(stats['restricted_skip'])} 篇")

    if not (n == 80 and same_hit and over_body == 0 and over_eff == 0 and max(stats["overlap"]) == 0):
        raise SystemExit("[FAIL] 离线硬关卡未通过")

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as fh:
        for r in out_rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"-> {OUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
