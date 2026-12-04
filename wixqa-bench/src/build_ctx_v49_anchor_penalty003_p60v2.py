"""R4.9 候选（离线诊断，非新实验）：R39 v4.8 锚点装配 + 仅恢复 OVERVIEW_PENALTY=0.03。

本文件由 src/build_ctx_v4_8_anchor_struct_p60v2.py 复制而来，除下列三处外逐字冻结：
  1. OVERVIEW_PENALTY 0.0 -> 0.03（唯一装配参数改动）；
  2. OUT_PATH 改为独立候选缓存，绝不覆盖 v4.7 / v4.8 历史产物；
  3. 文末 article_id 顺序断言放宽为集合一致（与 v4.7 同口径）：恢复降权后必然重排，
     若保留 v4.8 的逐位相等断言则无法构建；此项是校验口径，不参与任何装配/预算逻辑。
其余（锚点双向扩展、导语、配额、doc 类型、预算、金标隔离、diag 键名）全部冻结。

输入（只读）：
  data/cache/ctx_v4_4_p60v2.jsonl     冻结 L1 重排 Top-10 顺序与原切片（Arm A）
  data/raw/wix_kb_corpus.jsonl        按 article_id 取 KB 完整原文
  data/cache/doctype_deepseek.jsonl   6,221 篇文档类型先验（0 Token 离线资产）
  runs/index/probe60_v2.jsonl         60 题新题集顺序校验
  data/raw/wixqa_expertwritten.jsonl  仅用于文末离线关卡指标统计，绝不参与任何预算/扩展逻辑

相对 v4.7 的核心改进（无任何金标泄漏）：
  1. 候选恢复 Top-10 内对 overview 的排序降权（OVERVIEW_PENALTY = 0.03，同分保原序），
     同时保留 OVERVIEW_CAP = 3,800 的篇幅软封顶；这是相对 v4.8 的唯一装配参数改动。
  2. 将“触发封顶/配额时的前缀截断”替换为「短导语保底（开头 ~500 字）+ 原命中切片按段落/句末边界双向扩展 + 区间去重合并」：
     - 若全文 <= 目标配额，直接给全文；
     - 若全文 > 目标配额，先在 KB 原文中定位 v4.4 原切片的所有内容行作为锚点区间，保留开头短导语（~500 字）保底，
       再以锚点区间为中心向左右双向扩展并合并重叠区间，严格守住「只增不删、不冲掉原命中核心切片」底线。
  3. 其余参数与 v4.7 冻结规格完全一致：
     - RESTRICTED_DOCTYPES = {"marketing"} 不放开，保持 v4.4 原切片；
     - SINGLE_CAP = 8,000；OVERVIEW_CAP = 3,800；SHORT_ARTICLE_MAX = 2,500；
     - 三轮均衡配额（Pass 1 Top-1~3 均分增量 → Pass 2 排名 4..10 短文补全 → Pass 3 Top-1~3 余量回补）；
     - BODY_BUDGET = 20,000，目录与 [Doc i] 边界预算外单列，硬校验 effective_chars <= 22,000。

输出：data/cache/ctx_v4_8_anchor_struct_p60v2.jsonl（新文件，不覆盖任何既有缓存）

用法：
  .venv312/Scripts/python.exe src/build_ctx_v4_8_anchor_struct_p60v2.py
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

CTX_V44 = ROOT / "data" / "cache" / "ctx_v4_4_p60v2.jsonl"
KB_PATH = ROOT / "data" / "raw" / "wix_kb_corpus.jsonl"
DOCTYPE_PATH = ROOT / "data" / "cache" / "doctype_deepseek.jsonl"
EW_PATH = ROOT / "data" / "raw" / "wixqa_expertwritten.jsonl"
PROBE_PATH = ROOT / "runs" / "index" / "probe60_v2.jsonl"
OUT_PATH = ROOT / "data" / "cache" / "ctx_v49_anchor_penalty003_p60v2.jsonl"

BODY_BUDGET = 20_000
MAX_EFFECTIVE_CHARS = 22_000
SINGLE_CAP = 8_000
OVERVIEW_CAP = 3_800
OVERVIEW_PENALTY = 0.03
SHORT_ARTICLE_MAX = 2_500
MIN_GAIN = 200
LEAD_CHARS = 500

RESTRICTED_DOCTYPES = {"marketing"}
ALLOWED_DOCTYPES = {"howto", "troubleshoot", "policy", "reference", "overview"}

_HEADER_RE = re.compile(r"^\[Doc\s+\d+\]\s*([^\n]*)\n", re.DOTALL)
_SYNTH_HEADER_RE = re.compile(r"^\[[^\]]+\]$")
_SEP = "\n...\n"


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


def _nospace_with_map(text: str) -> tuple[str, list[int], list[int]]:
    """去除所有空白字符，并记录每个非空白字符在原文中的 [start, end) 偏移。"""
    chars: list[str] = []
    starts: list[int] = []
    ends: list[int] = []
    for idx, ch in enumerate(text):
        if not ch.isspace():
            chars.append(ch)
            starts.append(idx)
            ends.append(idx + 1)
    return "".join(chars), starts, ends


def _extract_content_sentences(base_body: str) -> list[str]:
    """提取 v4.4 原切片中的正文句/子句（跳过合成 [Section] 标签与 (前提:...) 注入行）。"""
    sents: list[str] = []
    for raw in base_body.splitlines():
        s = re.sub(r"\s+", " ", raw).strip()
        if not s or len(s) < 20 or _SYNTH_HEADER_RE.match(s) or s.startswith("(前提:"):
            continue
        parts = [p.strip() for p in re.split(r"(?<=[.!?:])\s+", s) if len(re.sub(r"\s+", "", p)) >= 20]
        if parts:
            sents.extend(parts)
        elif len(re.sub(r"\s+", "", s)) >= 20:
            sents.append(s)
    return sents


def locate_anchor_spans(kb_body: str, base_body: str) -> list[tuple[int, int]]:
    """在 kb_body 中定位 v4.4 原切片命中的全部正文区间 [start, end)。"""
    ns_kb, starts, ends = _nospace_with_map(kb_body)
    if not ns_kb:
        return []
    spans: list[tuple[int, int]] = []
    for sent in _extract_content_sentences(base_body):
        ns = re.sub(r"\s+", "", sent)
        probes = [ns]
        if len(ns) >= 40:
            probes.extend([ns[:40], ns[-40:]])
        matched = False
        for p in probes:
            pos = ns_kb.find(p)
            while pos != -1:
                os = starts[pos]
                oe = ends[pos + len(p) - 1]
                spans.append((os, oe))
                matched = True
                pos = ns_kb.find(p, pos + len(p))
            if matched:
                break
    if not spans:
        return []
    spans.sort()
    merged: list[tuple[int, int]] = [spans[0]]
    for s, e in spans[1:]:
        ps, pe = merged[-1]
        if s <= pe + 120:
            merged[-1] = (ps, max(pe, e))
        else:
            merged.append((s, e))
    return merged


def _snap_left_boundary(text: str, target: int, cur_start: int) -> int:
    """将左边界对齐到段落或句子起点，避免从词中截断。"""
    if target <= 30:
        return 0
    lo = max(0, target - 60)
    hi = min(cur_start, target + 40)
    if lo >= hi:
        return max(0, target)
    window = text[lo:hi]
    best = -1
    for sep in ("\n\n", "\n", ". ", "? ", "! "):
        idx = window.rfind(sep)
        if idx != -1:
            cand = lo + idx + len(sep)
            if cand <= cur_start:
                best = max(best, cand) if best != -1 else cand
    if best != -1:
        return best
    sp = text.rfind(" ", lo, min(cur_start, target + 1))
    return sp + 1 if sp != -1 else target


def _snap_right_boundary(text: str, cur_end: int, target: int) -> int:
    """将右边界对齐到段落或句子末尾，避免从词中截断。"""
    n = len(text)
    if target >= n - 30:
        return n
    lo = max(cur_end, target - 40)
    hi = min(n, target + 60)
    if lo >= hi:
        return min(n, target)
    window = text[lo:hi]
    best = -1
    for sep in ("\n\n", "\n", ".\n", ". ", "? ", "! "):
        idx = window.find(sep)
        if idx != -1:
            cand = lo + idx + (1 if sep.startswith(".") or sep.startswith("?") or sep.startswith("!") else 0)
            if cand >= cur_end:
                best = cand if best == -1 else min(best, cand)
    if best != -1:
        return best
    sp = text.rfind(" ", cur_end, min(n, target + 1))
    return sp if sp != -1 else min(n, target)


def _merge_intervals(ivs: list[tuple[int, int, bool]], gap: int = 30) -> list[tuple[int, int, bool]]:
    if not ivs:
        return []
    ivs_sorted = sorted(ivs, key=lambda x: (x[0], x[1]))
    out: list[tuple[int, int, bool]] = [ivs_sorted[0]]
    for s, e, is_a in ivs_sorted[1:]:
        ps, pe, pa = out[-1]
        if s <= pe + gap:
            out[-1] = (ps, max(pe, e), pa or is_a)
        else:
            out.append((s, e, is_a))
    return out


def _render_intervals(kb_body: str, ivs: list[tuple[int, int, bool]]) -> str:
    parts = [kb_body[s:e].strip() for s, e, _ in ivs if kb_body[s:e].strip()]
    return _SEP.join(parts)


def build_anchor_expanded_body(
    kb_body: str,
    base_body: str,
    limit: int,
    lead_chars: int = LEAD_CHARS,
) -> str:
    """短导语保底 + 原命中切片按节/句边界双向扩展 + 区间去重合并。"""
    if limit <= 0:
        return ""
    if len(kb_body) <= limit:
        return kb_body

    anchors = locate_anchor_spans(kb_body, base_body)
    if not anchors:
        return base_body if len(base_body) <= limit else trim_body(kb_body, limit)

    # 先把每个锚点稍微对齐到所在行/句边界，保持原切片完整
    snapped_anchors: list[tuple[int, int, bool]] = []
    for s, e in anchors:
        ns = _snap_left_boundary(kb_body, s, s)
        ne = _snap_right_boundary(kb_body, e, e)
        snapped_anchors.append((ns, ne, True))
    snapped_anchors = _merge_intervals(snapped_anchors, gap=40)

    # 构造开头短导语（400–600 字）
    lead_end = min(len(kb_body), lead_chars)
    cut = kb_body[:lead_end]
    floor = int(lead_chars * 0.6)
    best_lead = max(cut.rfind("\n"), cut.rfind(". "), cut.rfind(".\n"), cut.rfind("? "), cut.rfind("! "))
    if best_lead >= floor:
        lead_end = best_lead + 1
    lead_iv = (0, lead_end, False)

    ivs = _merge_intervals([lead_iv] + snapped_anchors, gap=40)
    rendered = _render_intervals(kb_body, ivs)

    # 若初始导语 + 锚点已超限：优先缩减或放弃导语，绝不丢弃锚点
    if len(rendered) > limit:
        ivs = list(snapped_anchors)
        rendered = _render_intervals(kb_body, ivs)
        if len(rendered) > limit:
            # 退回完整 v4.4 原切片（若原切片本身不超 limit）
            return base_body if len(base_body) <= limit else trim_body(base_body, limit)
        # 锚点装得下，看剩余空间还能否补一小段导语
        rem_for_lead = limit - len(rendered) - len(_SEP)
        if rem_for_lead >= 180 and ivs[0][0] > 180:
            small_lead_end = min(ivs[0][0], rem_for_lead)
            small_cut = trim_body(kb_body[:small_lead_end], small_lead_end)
            if len(small_cut) >= 150:
                cand_ivs = _merge_intervals([(0, len(small_cut), False)] + ivs, gap=40)
                if len(_render_intervals(kb_body, cand_ivs)) <= limit:
                    ivs = cand_ivs
                    rendered = _render_intervals(kb_body, ivs)

    # 双向扩展主循环：围绕锚点区间左右均衡扩展，直到吃满 limit 或覆盖全文
    n_kb = len(kb_body)
    for _ in range(80):
        cur_len = len(rendered)
        remaining = limit - cur_len
        if remaining <= 40:
            break
        anchor_idxs = [k for k, (s, e, is_a) in enumerate(ivs) if is_a and (s > 0 or e < n_kb)]
        if not anchor_idxs:
            break

        step = max(40, min(260, remaining // (2 * len(anchor_idxs))))
        progressed = False

        # 先尝试均衡双侧步长；若逼近限额，则逐半缩步长以填满余量
        for scale in (1.0, 0.5, 0.25):
            st = max(25, int(step * scale))
            cand_list = list(ivs)
            changed = False
            for k in anchor_idxs:
                s, e, is_a = cand_list[k]
                new_s = _snap_left_boundary(kb_body, max(0, s - st), s) if s > 0 else 0
                new_e = _snap_right_boundary(kb_body, e, min(n_kb, e + st)) if e < n_kb else n_kb
                if new_s < s or new_e > e:
                    cand_list[k] = (new_s, new_e, is_a)
                    changed = True
            if not changed:
                continue
            merged_cand = _merge_intervals(cand_list, gap=30)
            cand_text = _render_intervals(kb_body, merged_cand)
            if len(cand_text) <= limit and len(cand_text) > cur_len:
                ivs = merged_cand
                rendered = cand_text
                progressed = True
                break

        if not progressed:
            # 最后尝试单锚点微调（优先向前后扩展第一锚点），确保余量不浪费
            for k in anchor_idxs:
                s, e, is_a = ivs[k]
                room = limit - len(rendered)
                if room <= 30:
                    break
                for ns, ne in (
                    (_snap_left_boundary(kb_body, max(0, s - room), s), e),
                    (s, _snap_right_boundary(kb_body, e, min(n_kb, e + room))),
                ):
                    if ns == s and ne == e:
                        continue
                    cand_list = list(ivs)
                    cand_list[k] = (ns, ne, is_a)
                    merged_cand = _merge_intervals(cand_list, gap=30)
                    cand_text = _render_intervals(kb_body, merged_cand)
                    if len(cand_text) <= limit and len(cand_text) > len(rendered):
                        ivs = merged_cand
                        rendered = cand_text
                        progressed = True
                        break
                if progressed:
                    break
        if not progressed:
            break

    assert len(rendered) <= limit, f"anchor expansion overflow: {len(rendered)} > {limit}"
    return rendered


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
    assert len(v44) == 60 and len(probe_qids) == 60
    assert [r["qid"] for r in v44] == probe_qids, "v4.4 qid 顺序与 probe60_v2 不一致"

    out_rows: list[dict] = []
    missing_dt = 0
    total_docs = 0
    anchor_lines_total = 0
    anchor_lines_kept = 0
    spot_checks: dict[str, dict] = {}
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

        # v4.8：取消 overview 排序降权（OVERVIEW_PENALTY=0.0），保持与 v4.4 原序一致
        if OVERVIEW_PENALTY > 0:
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

        # 无任何金标泄漏：按无标签文档类型 + 三轮均衡配额 + 锚点双向扩展
        head_cands: list[int] = []
        short_tail_cands: list[int] = []
        cap_map: dict[int, int] = {}
        full_kb_map: dict[int, str] = {}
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
            max_target = min(len(rec["body"]), per_doc_cap)
            if max_target <= len(base_bodies[i]) + MIN_GAIN:
                continue
            cap_map[i] = max_target
            full_kb_map[i] = rec["body"]
            if i < 3:
                head_cands.append(i)
            elif i >= 3 and len(rec["body"]) <= SHORT_ARTICLE_MAX:
                short_tail_cands.append(i)

        # Pass 1: Top-1~3 均衡保底（均分当前可用增量，防止 Doc 1 独吞）
        if head_cands:
            avail = BODY_BUDGET - sum(len(b) for b in bodies)
            share = avail // len(head_cands)
            for idx in head_cands:
                target_limit = min(cap_map[idx], len(base_bodies[idx]) + share)
                if target_limit >= len(base_bodies[idx]) + MIN_GAIN:
                    cand = build_anchor_expanded_body(full_kb_map[idx], base_bodies[idx], target_limit)
                    if len(cand) > len(bodies[idx]) + MIN_GAIN:
                        bodies[idx] = cand

        # Pass 2: 排名 4..10 短文（<=2,500 字）在剩余正文预算内扩充
        for idx in short_tail_cands:
            other_body = sum(len(b) for j, b in enumerate(bodies) if j != idx)
            allowance = min(cap_map[idx], BODY_BUDGET - other_body)
            if allowance >= len(bodies[idx]) + MIN_GAIN:
                cand = build_anchor_expanded_body(full_kb_map[idx], base_bodies[idx], allowance)
                if len(cand) > len(bodies[idx]) + MIN_GAIN:
                    bodies[idx] = cand

        # Pass 3: Top-1~3 余量回补（若仍有剩余 BODY_BUDGET，按 0 -> 2 补至各自上限）
        for idx in head_cands:
            if len(bodies[idx]) >= cap_map[idx]:
                continue
            other_body = sum(len(b) for j, b in enumerate(bodies) if j != idx)
            allowance = min(cap_map[idx], BODY_BUDGET - other_body)
            if allowance > len(bodies[idx]) + MIN_GAIN:
                cand = build_anchor_expanded_body(full_kb_map[idx], base_bodies[idx], allowance)
                if len(cand) > len(bodies[idx]) + MIN_GAIN:
                    bodies[idx] = cand

        # 统计扩充状态与原切片内容行留存率
        for idx in head_cands + short_tail_cands:
            old_len = len(base_bodies[idx])
            new_len = len(bodies[idx])
            target_len = cap_map[idx]
            if new_len == old_len:
                stats["fallback"].append((qid, idx + 1, "budget"))
            elif new_len >= target_len - 30:
                stats["expanded"].append((qid, idx + 1, old_len, new_len))
            else:
                stats["partial"].append((qid, idx + 1, old_len, new_len))

            if new_len > old_len:
                ns_new = re.sub(r"\s+", "", bodies[idx])
                ns_kb = re.sub(r"\s+", "", full_kb_map[idx])
                for sent in _extract_content_sentences(base_bodies[idx]):
                    ns = re.sub(r"\s+", "", sent)
                    if ns not in ns_kb and (len(ns) < 40 or (ns[:40] not in ns_kb and ns[-40:] not in ns_kb)):
                        continue
                    anchor_lines_total += 1
                    if ns in ns_new or (len(ns) >= 40 and (ns[:40] in ns_new or ns[-40:] in ns_new)):
                        anchor_lines_kept += 1

        overview = build_overview(titles)
        texts = [
            render_doc(idx, titles[idx], bodies[idx], overview if idx == 0 else "")
            for idx in range(n_docs)
        ]

        # 严格校验边界格式与无重复前缀、无 40 位 hex article_id 泄漏
        assert texts[0].startswith("=== Candidate Documents ===\n[Doc 1] "), f"{qid}: texts[0] 开头格式异常"
        assert texts[0].endswith("[/Doc 1]"), f"{qid}: texts[0] 结尾格式异常"
        sep = "===========================\n"
        assert sep in texts[0], f"{qid}: texts[0] 缺少目录分隔线"
        body_after_ov = texts[0].split(sep, 1)[1]
        assert body_after_ov.startswith("[Doc 1] ") and body_after_ov.count("[Doc 1] ") == 1, f"{qid}: texts[0] 正文出现重复 [Doc 1] 前缀"
        for idx, t in enumerate(texts):
            if idx > 0:
                assert t.startswith(f"[Doc {idx + 1}] ") and t.endswith(f"[/Doc {idx + 1}]"), f"{qid}: Doc {idx + 1} 边界异常"
            assert not re.search(r"\b[0-9a-f]{40}\b", t), f"{qid}: Doc {idx + 1} 出现 article_id 泄漏"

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

        if qid == "expertwritten-0031":
            for it, b in zip(items, bodies):
                if it["article_id"].startswith("a4bf9c1c"):
                    kws = ["Expires in", "Expired", "Final", "Accepted", "Lost", "Disputed", "Action needed"]
                    spot_checks["0031"] = {
                        "len": len(b),
                        "kws_hit": sum(1 for kw in kws if kw.lower() in b.lower()),
                        "kws_total": len(kws),
                    }
        if qid == "expertwritten-0195":
            for rank_i, (it, b) in enumerate(zip(items, bodies), 1):
                if it["article_id"].startswith("7c0a5997"):
                    spot_checks["0195"] = {"rank": rank_i, "len": len(b)}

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
            "v48_body_chars": body_total,
            "v48_total_chars": new_total,
            "v48_effective_chars": new_eff,
            "v48_body_budget": BODY_BUDGET,
            "v48_max_effective_chars": MAX_EFFECTIVE_CHARS,
            "v48_overview_chars": len(overview),
            "v48_overview_penalty": OVERVIEW_PENALTY,
            "v48_lead_chars": LEAD_CHARS,
            "v48_expanded_docs": sorted({idx for q, idx, *_ in stats["expanded"] if q == qid}),
            "v48_partial_docs": sorted({idx for q, idx, *_ in stats["partial"] if q == qid}),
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
    anchor_ret = anchor_lines_kept / anchor_lines_total if anchor_lines_total else 1.0
    s0031 = spot_checks.get("0031", {})
    s0195 = spot_checks.get("0195", {})
    pass_0031 = s0031.get("kws_hit") == s0031.get("kws_total", 7)
    pass_anchor = anchor_ret >= 0.99

    print("=== v4.9 候选离线关卡 ctx_v49_anchor_penalty003_p60v2 ===")
    print(f"[{'PASS' if n == 60 else 'FAIL'}] n == 60: {n}")
    print(f"[{'PASS' if same_hit else 'FAIL'}] 双臂 all_hit 一致: Arm A {v44_hits}/60 vs v4.9候选 {hits}/60 (article_id 集合逐题一致，OVERVIEW_PENALTY={OVERVIEW_PENALTY:.2f})")
    print(f"[{'PASS' if over_body == 0 else 'FAIL'}] 全部 body_chars <= {BODY_BUDGET}: 超预算 {over_body} 题, max={max_body}")
    print(f"[{'PASS' if over_eff == 0 else 'FAIL'}] 全部 effective_chars <= {MAX_EFFECTIVE_CHARS}: 超限 {over_eff} 题, max={max_eff}, 触发 metrics.py 24,000 截断 {over_eff} 题")
    print(f"[{'PASS' if max(stats['overlap']) == 0 else 'FAIL'}] 同篇区间重叠 == 0: max={max(stats['overlap'])}")
    print(f"[{'PASS' if pass_anchor else 'FAIL'}] 原切片内容行留存率: {anchor_lines_kept}/{anchor_lines_total} ({anchor_ret:.2%})")
    print(f"[{'PASS' if pass_0031 else 'FAIL'}] 定向复核 0031 (a4bf9c1c): len={s0031.get('len')} 状态词命中 {s0031.get('kws_hit')}/{s0031.get('kws_total')}")
    print(f"[INFO] 定向复核 0195 (7c0a5997): rank={s0195.get('rank')}, len={s0195.get('len')} (v4.7 为 rank=7, len=1825)")
    print(f"missing_doctype    = {missing_dt}/{total_docs}")
    print(f"avg_total_chars    = {avg_total:,.1f} (包含目录与边界)")
    print(f"avg_body_chars     = {avg_body:,.1f} (纯正文)")
    print(f"avg_overview_chars = {avg_ov:,.1f}")
    print(f"avg_gold_body      = {avg_gold_body:,.1f} (纯金标正文，含金量 {avg_gold_body / avg_body:.1%})")
    print(f"avg_ret_recall     = {sum(stats['recall'])/n:.4f}")
    if bq:
        print(f"B 类（金标短文<=2500字且进 v4.4 Top-10）{bq} 题 / 涉及 {bdocs} 篇金标短文："
              f"题级金标全文覆盖 v4.4 {bv}/{bq} ({bv/bq:.1%}) -> v4.8 {bc}/{bq} ({bc/bq:.1%})")
    print(f"扩充统计: full {len(stats['expanded'])} 篇, partial {len(stats['partial'])} 篇, "
          f"fallback {len(stats['fallback'])} 篇, Top-1~3 受限 doctype 跳过 {len(stats['restricted_skip'])} 篇")

    if not (n == 60 and same_hit and over_body == 0 and over_eff == 0 and max(stats["overlap"]) == 0 and pass_anchor and pass_0031):
        raise SystemExit("[FAIL] 离线硬关卡未通过")

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as fh:
        for r in out_rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"-> {OUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
