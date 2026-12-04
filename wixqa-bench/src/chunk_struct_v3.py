"""结构切分 v3：h2 / h4 两级 + 语义单元累积优化版。

在 v2 (`src/chunk_struct.py`) 基础上修复四项问题，保留三档表格切分规则：
1. 段内短块（<100 字）兼容：支持段首向后合并、段末向前合并、段内相邻合并与边界再平衡
   （同一最小结构段 path / key 内，合并后 ≤400 软上限，不跨 path、不混入表格）。
2. 超长块（>400 字）治理：
   - 无标题文章阈值与 cap (400) 对齐：≤400 整篇一块 (`whole`)，>400 按单元切分 (`nohead`)；
   - 修正 `accumulate` 空格长度漏算（+1）与无界尾部合并超限；
   - 修正 Tier C `cell_subunits` 仅在单片段时才调 `sentence_pack` 的漏切问题，并扣除同行前缀预算；
   - 保持单句原子性，不从句子中间硬切。
3. 表格块 `path` 补齐：所有表格块均保留 `篇名 [> h2 [> h4]] > 表名 [> 行键 [> 子项名]]`，
   修复 v2 中位于导语区或无标题文章的表格块仅有篇名的问题。
4. 五类异构节点（`intro` / `whole` & `nohead` / `section` / `h4` & `h3` / `table_*`）统一输出规范字段。

用法
----
    python src/chunk_struct_v3.py
    python src/chunk_struct_v3.py --stats --out data/cache/chunks_struct_v3_t300.jsonl
"""
from __future__ import annotations

import argparse
import html as htmllib
import json
import re
import statistics as st
import sys
from pathlib import Path

TAG = re.compile(r"<[^>]+>")
WS = re.compile(r"\s+")
SENT = re.compile(r"(?<=[.!?])\s+")
HEAD = re.compile(r"<h([234])[^>]*>(.*?)</h\1>", re.S | re.I)
TABLE = re.compile(r"<table.*?</table>", re.S | re.I)
TR = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S | re.I)
CELL = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.S | re.I)
CELL_SPLIT = re.compile(r"</(?:li|div|p)>", re.I)
BR_SPLIT = re.compile(r"<br\s*/?>", re.I)
NOTE_SPLIT = re.compile(r"(?=(?:Note|Tip|Important|Learn more)\s*:)", re.I)
COND_STRONG = re.compile(
    r"(?i)\b(before you begin|you must|must first|only available|not available"
    r"|require[sd]?|you'll need|you will need)\b"
)
COND_SKIP = re.compile(
    r"(?i)^(the below|the following|below are|read on|click a provider|to learn more"
    r"|you can|you may|you could|we recommend|feel free|if you need support)\b"
)
COND_START = re.compile(r"(?i)^(if|to|you|before|each|as|in order to|please|when)\b")
LABEL = re.compile(r"([A-Z][A-Za-z0-9 &/'\-]{1,38}):\s")

DEFAULT_TARGET = 300
DEFAULT_CAP = 400
DEFAULT_MIN_PIECE = 100
TABLE_WHOLE = 600
CELL_RISK = 400
MIN_UNIT = 8
MAX_TABLE_NAME = 80

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DEFAULT_OUT = ROOT / "data" / "cache" / "chunks_struct_v3_t300.jsonl"


def plain(s: str) -> str:
    return WS.sub(" ", htmllib.unescape(TAG.sub(" ", s))).strip()


MD_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
MD_EMPH = re.compile(r"(\*\*|__|\*|_|`)(.+?)\1")


def md_plain(s: str) -> str:
    """Markdown → 纯文本（`[文字](链接)` 只留文字）。"""
    s = MD_LINK.sub(r"\1", s)
    s = MD_EMPH.sub(r"\2", s)
    return WS.sub(" ", s).strip()


def join(*xs: str) -> str:
    parts = [WS.sub(" ", x).strip() for x in xs if x and WS.sub(" ", x).strip()]
    return " > ".join(parts)


# ---------------------------------------------------------------- 文本单元与合并


def _merge_short_fragments(pieces: list[str], min_len: int) -> list[str]:
    """将过短碎片并入相邻单元（不丢弃）。"""
    merged: list[str] = []
    carry = ""
    for t in pieces:
        if carry:
            t = f"{carry} {t}"
            carry = ""
        if len(t) < min_len:
            carry = t
            continue
        merged.append(t)
    if carry:
        if merged:
            merged[-1] = f"{merged[-1]} {carry}"
        else:
            merged.append(carry)
    return merged


def text_units(segment_html: str) -> list[str]:
    """一段 HTML → 语义单元列表（保留原文顺序）。"""
    raw: list[str] = []
    for block in CELL_SPLIT.split(segment_html):
        for piece in BR_SPLIT.split(block):
            t = plain(piece).lstrip("·").strip()
            t = re.sub(r"^[-–—]\s+", "", t).strip()
            if t:
                raw.append(t)

    merged = _merge_short_fragments(raw, MIN_UNIT)

    units: list[str] = []
    for t in merged:
        if len(t) > 150 and NOTE_SPLIT.search(t):
            parts = [x.strip() for x in NOTE_SPLIT.split(t) if x.strip()]
            if len(parts) > 1:
                units.extend(parts)
                continue
        units.append(t)
    return units


def _split_unit_sents(u: str) -> list[str]:
    """将单个多句单元按句拆开（仅用于短块再平衡），保持单句完整性。"""
    ss = [s.strip() for s in SENT.split(u) if s.strip()]
    ss = _merge_short_fragments(ss, MIN_UNIT)
    return ss if len(ss) >= 2 else [u]


def _consolidate_short(
    chunks: list[tuple[list[str], str | None]],
    min_piece: int,
    cap: int,
    joiner: str = " ",
) -> list[tuple[str, str | None]]:
    """在同一 key 内对 <min_piece 的块执行段首向后、段末向前、段内合并与再平衡。"""
    if len(chunks) <= 1 or min_piece <= 0:
        return [(joiner.join(u), k) for u, k in chunks if u]

    work = [(list(u), k) for u, k in chunks if u]

    def try_rebalance(i: int, n: int, cand_units: list[str], key_i: str | None) -> bool:
        units_i = work[i][0]
        if len(cand_units) < 2:
            return False
        if n > i:
            for k in range(1, len(cand_units)):
                new_i = units_i + cand_units[:k]
                new_n = cand_units[k:]
                if min_piece <= len(joiner.join(new_i)) <= cap and min_piece <= len(joiner.join(new_n)) <= cap:
                    work[i] = (new_i, key_i)
                    work[n] = (new_n, key_i)
                    return True
        else:
            for k in range(1, len(cand_units)):
                new_n = cand_units[:-k]
                new_i = cand_units[-k:] + units_i
                if min_piece <= len(joiner.join(new_i)) <= cap and min_piece <= len(joiner.join(new_n)) <= cap:
                    work[n] = (new_n, key_i)
                    work[i] = (new_i, key_i)
                    return True
        return False

    changed = True
    while changed:
        changed = False
        for i in range(len(work)):
            units_i, key_i = work[i]
            len_i = len(joiner.join(units_i))
            if len_i >= min_piece:
                continue

            # 候选同 key 邻居顺序：段首优先向右，段末优先向左，段内优先较短者
            candidates: list[int] = []
            if i == 0:
                if i + 1 < len(work) and work[i + 1][1] == key_i:
                    candidates.append(i + 1)
            elif i == len(work) - 1:
                if i - 1 >= 0 and work[i - 1][1] == key_i:
                    candidates.append(i - 1)
            else:
                nbrs = []
                if work[i - 1][1] == key_i:
                    nbrs.append((len(joiner.join(work[i - 1][0])), i - 1))
                if work[i + 1][1] == key_i:
                    nbrs.append((len(joiner.join(work[i + 1][0])), i + 1))
                nbrs.sort()
                candidates = [idx for _, idx in nbrs]

            # 1) 直接合并（合并后 ≤ cap）
            for n in candidates:
                units_n = work[n][0]
                merged_units = units_i + units_n if n > i else units_n + units_i
                if len(joiner.join(merged_units)) <= cap:
                    lo, hi = min(i, n), max(i, n)
                    work[lo : hi + 1] = [(merged_units, key_i)]
                    changed = True
                    break
            if changed:
                break

            # 2) 直接合并超 cap 时，尝试从同 key 邻居借调边界单元（或边界句）再平衡
            for n in candidates:
                units_n = work[n][0]
                if try_rebalance(i, n, units_n, key_i):
                    changed = True
                    break
                if joiner == " ":
                    if len(units_n) == 1:
                        exp = _split_unit_sents(units_n[0])
                    elif n > i:
                        exp = _split_unit_sents(units_n[0]) + units_n[1:]
                    else:
                        exp = units_n[:-1] + _split_unit_sents(units_n[-1])
                    if len(exp) > len(units_n) and try_rebalance(i, n, exp, key_i):
                        changed = True
                        break
            if changed:
                break

    return [(joiner.join(u), k) for u, k in work]


def _pack_simple_units(
    units: list[str],
    target: int,
    cap: int,
    min_piece: int,
    joiner: str = " ",
) -> list[str]:
    """将纯字符串单元序列打包成块并做短块合并，严格计入连接符长度。"""
    if not units:
        return []
    sep = len(joiner)
    raw_chunks: list[tuple[list[str], str | None]] = []
    buf: list[str] = []
    cur = 0
    for u in units:
        if len(u) > cap:
            if buf:
                raw_chunks.append((buf, None))
                buf, cur = [], 0
            raw_chunks.append(([u], None))
            continue
        add = len(u) + (sep if buf else 0)
        if buf and cur + add > cap:
            raw_chunks.append((buf, None))
            buf, cur = [u], len(u)
        else:
            buf.append(u)
            cur += add
        if cur >= target:
            raw_chunks.append((buf, None))
            buf, cur = [], 0
    if buf:
        raw_chunks.append((buf, None))
    return [t for t, _ in _consolidate_short(raw_chunks, min_piece, cap, joiner)]


def sentence_pack(
    text: str,
    target: int,
    cap: int,
    min_piece: int = DEFAULT_MIN_PIECE,
) -> list[str]:
    """超长单元兜底：按句打包（短残句合并而非丢弃），单句超长整句保留；纯枚举按逗号切。"""
    raw_sents = [s.strip() for s in SENT.split(text) if s.strip()]
    sents = _merge_short_fragments(raw_sents, MIN_UNIT)
    if len(sents) <= 1:
        if text.count(",") >= 8:  # 纯枚举（国家/币种/参数清单）
            comma_items = [x.strip() for x in text.split(",") if x.strip()]
            return _pack_simple_units(comma_items, target, cap, min_piece, joiner=", ")
        return [text]  # 整句保留，不从句子中间硬切
    return _pack_simple_units(sents, target, cap, min_piece, joiner=" ")


def accumulate(
    items: list[tuple[str, str | None]],
    target: int,
    cap: int,
    min_piece: int = DEFAULT_MIN_PIECE,
    hard_split: bool = True,
    joiner: str = " ",
) -> list[tuple[str, str | None]]:
    """[(text, key)] → 累积成块。key 不同不合并；支持首/中/末短块合并与再平衡。"""
    sep = len(joiner)
    raw_chunks: list[tuple[list[str], str | None]] = []
    buf: list[str] = []
    cur = 0
    cur_key: str | None = None

    def flush() -> None:
        nonlocal buf, cur, cur_key
        if buf:
            raw_chunks.append((buf, cur_key))
        buf, cur, cur_key = [], 0, None

    for text, key in items:
        if len(text) > cap:
            flush()
            if hard_split:
                for piece in sentence_pack(text, target, cap, min_piece):
                    raw_chunks.append(([piece], key))
            else:
                raw_chunks.append(([text], key))
            continue
        if buf and key != cur_key:
            flush()
        add = len(text) + (sep if buf else 0)
        if buf and cur + add > cap:
            flush()
            add = len(text)
        buf.append(text)
        cur += add
        cur_key = key
        if cur >= target:
            flush()
    flush()

    return _consolidate_short(raw_chunks, min_piece, cap, joiner)


# ---------------------------------------------------------------- 表格


def table_cells(raw: str) -> list[list[str]]:
    rows = TR.findall(raw)
    return [[plain(c) for c in CELL.findall(r)] for r in rows]


def table_cells_raw(raw: str) -> list[list[str]]:
    """原始单元格 HTML（保留 <li>/<div>/<br>，行内切必须用它）。"""
    rows = TR.findall(raw)
    return [CELL.findall(r) for r in rows]


def header_line(cells: list[list[str]]) -> str:
    if not cells:
        return ""
    names = [h for h in cells[0] if h]
    return f"表头: {' | '.join(names)}" if names else ""


def derive_table_name(header: list[str]) -> str:
    """从表头推导简洁规范的表名，确保任何表格块都有 path 子节点。"""
    if len(header) == 2 and header[0].strip() and not header[1].strip():
        name = header[0].strip()
    else:
        names = [h.strip() for h in header if h.strip()]
        name = " | ".join(names) if names else "Table"
    if len(name) > MAX_TABLE_NAME:
        cut = name[:MAX_TABLE_NAME]
        sep_pos = cut.rfind(" | ")
        if sep_pos >= MAX_TABLE_NAME // 2:
            cut = cut[:sep_pos]
        else:
            sp_pos = cut.rfind(" ")
            if sp_pos >= MAX_TABLE_NAME // 2:
                cut = cut[:sp_pos]
        name = f"{cut.rstrip(' |')}…"
    return name


def render_row(row: list[str], header: list[str], labeled: bool = False) -> str:
    """一行 → 文本（2 列用 `key: val`，≥3 列按列序 ` | ` 分隔）。"""
    if len(row) == 2:
        key, val = row[0].strip(), row[1].strip()
        if key and val:
            return f"{key}: {val}"
        return val or key
    parts = []
    for i, v in enumerate(row):
        v = v.strip()
        if not v:
            continue
        name = header[i].strip() if i < len(header) else ""
        parts.append(f"{name}: {v}" if (labeled and name) else v)
    return " | ".join(parts)


def cell_subunits(
    raw_cell: str,
    target: int,
    cap: int,
    inner_cap: int | None = None,
) -> list[str]:
    """单元格内部按 li/div → br → · → 句 → 逗号 拆；短残片并入相邻单元，不丢。"""
    pieces: list[str] = []
    for block in CELL_SPLIT.split(raw_cell):
        for piece in BR_SPLIT.split(block):
            t = plain(piece).lstrip("·").strip()
            t = re.sub(r"^[-–—]\s+", "", t).strip()
            if t:
                pieces.append(t)

    merged = _merge_short_fragments(pieces, 12)
    eff_cap = inner_cap if inner_cap is not None else CELL_RISK
    eff_target = min(target, eff_cap)

    units: list[str] = []
    for u in merged:
        if len(u) > eff_cap:
            units.extend(sentence_pack(u, eff_target, eff_cap))
        else:
            units.append(u)
    return units


def table_blocks(
    raw: str,
    section_path: str,
    target: int,
    cap: int,
    premise: str = "",
) -> list[dict]:
    """一个 <table> → 若干块 dict（path / body / kind / tier）。"""
    cells = table_cells(raw)
    if not cells:
        return []
    header = cells[0]
    body_rows = cells[1:]
    total = len(plain(raw))
    max_cell = max((len(c) for r in cells for c in r), default=0)
    hline = header_line(cells)
    tname = derive_table_name(header)
    base_path = join(section_path, tname)

    def wrap(row_texts: list[str], path: str, tier: str) -> dict:
        lines = ([hline] if hline else []) + row_texts
        body = "\n".join(lines)
        if premise:
            body = f"(前提: {premise})\n{body}"
        return {"path": path, "body": body, "kind": f"table_{tier}", "tier": tier}

    # A 档：整表 ≤600 字，整表一块
    if total <= TABLE_WHOLE:
        rows = [render_row(r, header) for r in body_rows if any(x.strip() for x in r)]
        return [wrap(rows, base_path, "a")]

    # B / C 档：>600 字按行累积；存在单元格 >400 时行内切
    tier = "c" if max_cell > CELL_RISK else "b"
    raw_cells = table_cells_raw(raw)
    items: list[tuple[str, str | None]] = []
    single_row_keys: dict[str, str] = {}

    for ri, row in enumerate(body_rows, start=1):
        if not any(x.strip() for x in row):
            continue
        row_text = render_row(row, header)
        max_in_row = max((len(x) for x in row), default=0)
        if len(row_text) <= cap or max_in_row <= cap:
            items.append((row_text, None))
            rkey = row[0].strip() if row else ""
            if rkey and rkey != tname:
                single_row_keys[row_text] = rkey
            continue

        j = max(range(len(row)), key=lambda k: len(row[k]))
        key = row[0].strip() if j != 0 else (header[0].strip() if header else "")
        long_name = header[j].strip() if j < len(header) else ""
        raw_row = raw_cells[ri] if ri < len(raw_cells) else []
        raw_cell = raw_row[j] if j < len(raw_row) else ""

        other_parts = []
        for i, v in enumerate(row):
            if i == j or not v.strip():
                continue
            name = header[i].strip() if i < len(header) else ""
            other_parts.append(f"{name}: {v.strip()}" if name else v.strip())
        prefix_len = (
            sum(len(p) for p in other_parts)
            + 3 * len(other_parts)
            + (len(long_name) + 2 if long_name else 0)
        )
        inner_cap = max(160, cap - prefix_len)

        subs = cell_subunits(raw_cell or row[j], target, cap, inner_cap=inner_cap)
        labs = [m.group(1).strip() for m in (LABEL.match(x) for x in subs) if m]
        if key and key != tname:
            item_key: str | None = f"{key} > {labs[0]}" if len(subs) == 1 and labs else key
        else:
            item_key = labs[0] if len(subs) == 1 and labs else None

        for sub in subs:
            piece = f"{long_name}: {sub}" if long_name and not LABEL.match(sub) else sub
            parts = []
            for i, v in enumerate(row):
                if not v.strip():
                    continue
                if i == j:
                    parts.append(piece)
                    continue
                name = header[i].strip() if i < len(header) else ""
                parts.append(f"{name}: {v.strip()}" if name else v.strip())
            items.append((" | ".join(parts), item_key))

    blocks = []
    for text, key in accumulate(items, target, cap, hard_split=False, joiner="\n"):
        if key:
            path = join(base_path, key)
        elif "\n" not in text and text in single_row_keys:
            path = join(base_path, single_row_keys[text])
        else:
            path = base_path
        blocks.append(wrap([text], path, tier))
    return blocks


def premise_of(text: str, limit: int = 90) -> str:
    """从表前正文里取最近的一句强前提句，压到 ≤limit 字。"""
    if not text:
        return ""
    for s in reversed([x.strip() for x in SENT.split(text) if x.strip()]):
        if len(s) < 25 or s.endswith(":") or COND_SKIP.match(s) or not COND_START.match(s):
            continue
        s = WS.sub(" ", s)
        s = re.sub(r"(?i)^(before you begin|important|note|please note)\s*:\s*", "", s)
        if not COND_STRONG.search(s):
            continue
        if len(s) > limit:
            cut = s[:limit]
            pos = max(cut.rfind(", "), cut.rfind("; "))
            cut = cut[:pos] if pos >= int(limit * 0.6) else cut.rsplit(" ", 1)[0]
            s = f"{cut.rstrip(',;:')}…"
        return s
    return ""


# ---------------------------------------------------------------- 文章


def split_tables(segment_html: str) -> list[tuple[str, str]]:
    """段落 → [('text', html) | ('table', raw)]，保持顺序。"""
    parts: list[tuple[str, str]] = []
    pos = 0
    for m in TABLE.finditer(segment_html):
        if m.start() > pos:
            parts.append(("text", segment_html[pos : m.start()]))
        parts.append(("table", m.group(0)))
        pos = m.end()
    if pos < len(segment_html):
        parts.append(("text", segment_html[pos:]))
    return parts


def article_chunks(
    art: dict,
    target: int = DEFAULT_TARGET,
    cap: int = DEFAULT_CAP,
) -> list[dict]:
    aid = str(art.get("id") or art.get("article_id") or "")
    title = WS.sub(" ", (art.get("title") or "")).strip()
    body_html = art.get("html_content") or ""
    if not plain(body_html):
        body_html = md_plain(art.get("contents") or "")
    body_plain = plain(body_html)
    if not body_plain or body_plain.lower() == title.lower():
        return []
    out: list[dict | None] = []

    def emit(path: str, body: str, kind: str, sec_len: int = 0, **extra) -> int | None:
        body = body.strip()
        if not body:
            return None
        norm_path = WS.sub(" ", path).strip()
        rec: dict = {
            "article_id": aid,
            "seq": len(out),
            "path": norm_path,
            "kind": kind,
            "section_len": sec_len,
            "text": f"[{norm_path}] {body}" if norm_path else body,
            "body": body,
        }
        rec.update(extra)
        out.append(rec)
        return len(out) - 1

    def run_segment(path: str, seg_html: str, kind: str) -> None:
        """一段：文本按单元累积，表格走表格规则；同段跨表短正文块合并但不混入表格。"""
        last_text = ""
        prose_len = len(plain(TABLE.sub(" ", seg_html)))
        prose_idxs: list[int] = []
        for typ, raw in split_tables(seg_html):
            if typ == "table":
                for b in table_blocks(raw, path, target, cap, premise_of(last_text)):
                    emit(b["path"], b["body"], b["kind"], prose_len, table_tier=b["tier"])
                last_text = ""
                continue
            units = text_units(raw)
            last_text = plain(raw)
            if not units:
                continue
            for text, _ in accumulate([(u, None) for u in units], target, cap):
                idx = emit(path, text, kind, prose_len)
                if idx is not None:
                    prose_idxs.append(idx)

        # 同 path 同 kind 内若被行内表格拆出 <100 正文残片，在不超 cap 时合并正文、表格仍独立成块
        changed = True
        while changed and len(prose_idxs) > 1:
            changed = False
            for p in range(len(prose_idxs) - 1):
                ia, ib = prose_idxs[p], prose_idxs[p + 1]
                ca, cb = out[ia], out[ib]
                assert ca is not None and cb is not None
                ba, bb = ca["body"], cb["body"]
                if (len(ba) < DEFAULT_MIN_PIECE or len(bb) < DEFAULT_MIN_PIECE) and len(ba) + 1 + len(bb) <= cap:
                    merged = f"{ba} {bb}"
                    keep, drop = (ia, ib) if len(ba) >= len(bb) else (ib, ia)
                    kept = out[keep]
                    assert kept is not None
                    kept["body"] = merged
                    kept["text"] = f"[{kept['path']}] {merged}" if kept["path"] else merged
                    out[drop] = None
                    prose_idxs.pop(p + 1 if drop == ib else p)
                    changed = True
                    break

    heads = [(m.start(), m.end(), int(m.group(1)), plain(m.group(2))) for m in HEAD.finditer(body_html)]
    if not heads:
        parts = split_tables(body_html)
        prose = " ".join(x for typ, raw in parts if typ == "text" for x in [plain(raw)] if x)
        if prose and len(prose) <= cap:
            # 无标题短文（≤cap）：正文合并成一块，表格各自走三档并保留表名 path
            emit(title, prose, "whole", len(prose))
            for i, (typ, raw) in enumerate(parts):
                if typ != "table":
                    continue
                before = " ".join(plain(q) for t2, q in parts[:i] if t2 == "text")
                for b in table_blocks(raw, title, target, cap, premise_of(before)):
                    emit(b["path"], b["body"], b["kind"], len(prose), table_tier=b["tier"])
        else:
            run_segment(title, body_html, "nohead")
    else:
        if heads[0][0] > 0:
            run_segment(title, body_html[: heads[0][0]], "intro")

        i = 0
        while i < len(heads):
            _, end, lvl, htxt = heads[i]
            if lvl in (3, 4):
                nxt = heads[i + 1][0] if i + 1 < len(heads) else len(body_html)
                run_segment(join(title, htxt), body_html[end:nxt], f"h{lvl}")
                i += 1
                continue

            cur_h2 = htxt
            j = i + 1
            while j < len(heads) and heads[j][2] != 2:
                j += 1
            sec_end = heads[j][0] if j < len(heads) else len(body_html)
            h4s = [k for k in range(i + 1, j) if heads[k][2] in (3, 4)]
            if not h4s:
                run_segment(join(title, cur_h2), body_html[end:sec_end], "section")
            else:
                pre = body_html[end : heads[h4s[0]][0]]
                for idx, k in enumerate(h4s):
                    _, he, klvl, htxt4 = heads[k]
                    hend = heads[h4s[idx + 1]][0] if idx + 1 < len(h4s) else sec_end
                    seg = body_html[he:hend]
                    if idx == 0 and pre.strip():
                        if "<table" in pre.lower():
                            run_segment(join(title, cur_h2), pre, "section")
                        else:
                            seg = pre + seg
                    run_segment(join(title, cur_h2, htxt4), seg, f"h{klvl}")
            i = j

    cleaned = [c for c in out if c is not None]
    for seq_idx, rec in enumerate(cleaned):
        rec["seq"] = seq_idx
    return cleaned


def build_chunks(
    kb: dict[str, dict],
    target: int = DEFAULT_TARGET,
    cap: int = DEFAULT_CAP,
) -> list[dict]:
    chunks: list[dict] = []
    for aid, art in kb.items():
        chunks.extend(article_chunks({**art, "id": aid}, target, cap))
    return chunks


def load_kb(path: Path) -> dict[str, dict]:
    kb: dict[str, dict] = {}
    with path.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            kb[str(r["id"])] = r
    return kb


def print_stats(kb: dict[str, dict], chunks: list[dict], target: int, cap: int) -> None:
    lens = sorted(len(c["body"]) for c in chunks)
    n = len(lens)
    q = lambda p: lens[min(n - 1, int(n * p))]
    by_kind: dict[str, int] = {}
    for c in chunks:
        by_kind[c["kind"]] = by_kind.get(c["kind"], 0) + 1
    tiers = {k: by_kind.get(f"table_{k}", 0) for k in "abc"}
    covered = len({c["article_id"] for c in chunks})
    print(f"文章 {covered}/{len(kb)} 篇 → 块 {n}（target={target} cap={cap}）")
    for k, v in sorted(by_kind.items()):
        print(f"  {k:10s} {v}")
    print(
        f"  块长 p10={q(.1)} p25={q(.25)} p50={q(.5)} p75={q(.75)} "
        f"p90={q(.9)} p99={q(.99)} max={lens[-1]} mean={int(st.mean(lens))}"
    )
    for lo, hi, name in [
        (0, 100, "<100"),
        (100, 200, "100-200"),
        (200, 300, "200-300"),
        (300, 401, "300-400"),
        (401, 100000, ">400"),
    ]:
        cnt = sum(1 for x in lens if lo <= x < hi)
        print(f"  {name:8s} {cnt:6d} ({100*cnt/n:5.1f}%)")
    print(f"  表格块按档: a={tiers['a']} b={tiers['b']} c={tiers['c']}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kb", default=str(RAW / "wix_kb_corpus.jsonl"))
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="块清单 jsonl 输出路径")
    ap.add_argument("--target", type=int, default=DEFAULT_TARGET)
    ap.add_argument("--cap", type=int, default=DEFAULT_CAP)
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--show", default="", help="按篇名子串打印某篇的切分结果")
    args = ap.parse_args()

    kb = load_kb(Path(args.kb))
    chunks = build_chunks(kb, args.target, args.cap)

    if args.show:
        key = args.show.lower()
        for aid, art in kb.items():
            if key not in (art.get("title") or "").lower():
                continue
            print(f"### {art.get('title')}  ({len(art.get('html_content') or '')} 字节 HTML)")
            for c in article_chunks({**art, "id": aid}, args.target, args.cap):
                print(f"  #{c['seq']} [{c['kind']}] len={len(c['body'])} path={c['path'][:110]}")
                print(f"      {c['body'][:150]}")
            print()

    if args.stats or not args.out:
        print_stats(kb, chunks, args.target, args.cap)

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as f:
            for i, c in enumerate(chunks):
                f.write(json.dumps({"idx": i, **c}, ensure_ascii=False) + "\n")
        print(f"块清单已写入 {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
