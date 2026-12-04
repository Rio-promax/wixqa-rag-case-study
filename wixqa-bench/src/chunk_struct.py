"""结构切分 v2：h2 / h4 两级 + 语义单元累积（2026-11-24 定稿）。

规格见 docs/12_chunk_struct_v2.md，本文件只做实现，不改 src/chunk_h2.py。

规则摘要
--------
边界：h2、h4（h3 全库仅 3 个，保留分支）；hr / p 不作边界。
单元：`</li>` → `</div>` → `<br>` → Note/Tip 前 → 句号问号 → 逗号 → 整句保留。
累积：满 target(300) 切出，上限 cap(400) 软约束；末尾 < min_piece(100) 并入前块。
path：篇名 > h2 > h4，不计入块长。h4 切多块时每块都带同一 path。
无标题文章：正文 ≤1500 整篇一块；>1500 走同一套单元规则。表格不受此限。
表格（363 个，见规格 5.1/5.2）：
    A 整表 ≤600 字            → 整表一块
    B >600 且无单元格 >400    → 按行累积，每块带表头列名
    C >600 且存在单元格 >400  → 按行累积；超长行拆单元格内部（li/div/br/·/句/逗号）
    列名内联仅 ≥3 列；空表头跳过；26 张含条件词的表格加 `(前提: …)`。

用法
----
    python src/chunk_struct.py --stats
    python src/chunk_struct.py --target 300 --out data/cache/chunks_struct_v2_t300.jsonl
    python src/chunk_struct.py --target 200 --out data/cache/chunks_struct_v2_t200.jsonl
    python src/chunk_struct.py --show "Troubleshooting Third Party"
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
# 表格导语/营销语不是前提：`The below …`、`Click … to check`、`Read on …`
COND_SKIP = re.compile(
    r"(?i)^(the below|the following|below are|read on|click a provider|to learn more"
    r"|you can|you may|you could|we recommend|feel free|if you need support)\b"
)
# 前提句的合法开头：条件从句或义务句。`However…`、`Cross-border transfers…` 这类
# 顺承句/法律样板句不是这张表的前提。
COND_START = re.compile(r"(?i)^(if|to|you|before|each|as|in order to|please|when)\b")
LABEL = re.compile(r"([A-Z][A-Za-z0-9 &/'\-]{1,38}):\s")

DEFAULT_TARGET = 300
DEFAULT_CAP = 400
DEFAULT_MIN_PIECE = 100
TABLE_WHOLE = 600
CELL_RISK = 400
NOHEAD_WHOLE = 1500
MIN_UNIT = 8

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"


def plain(s: str) -> str:
    return WS.sub(" ", htmllib.unescape(TAG.sub(" ", s))).strip()


MD_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
MD_EMPH = re.compile(r"(\*\*|__|\*|_|`)(.+?)\1")


def md_plain(s: str) -> str:
    """Markdown → 纯文本（`[文字](链接)` 只留文字）。contents 字段是 md。"""
    s = MD_LINK.sub(r"\1", s)
    s = MD_EMPH.sub(r"\2", s)
    return WS.sub(" ", s).strip()


# ---------------------------------------------------------------- 文本单元


def text_units(segment_html: str) -> list[str]:
    """一段 HTML → 语义单元列表（保留原文顺序）。

    短于 MIN_UNIT 的残片**不丢弃**：`Customer Email`、`Tip:` 这类本身是知识点或
    语义标签。碎片并入相邻单元——有前块接前块，否则挂到后一块开头。
    """
    raw: list[str] = []
    for block in CELL_SPLIT.split(segment_html):
        for piece in BR_SPLIT.split(block):
            t = plain(piece)
            t = t.lstrip("·").strip()
            t = re.sub(r"^[-–—]\s+", "", t).strip()
            if t:
                raw.append(t)

    merged: list[str] = []
    carry = ""
    for t in raw:
        if carry:
            t = f"{carry} {t}"
            carry = ""
        if len(t) < MIN_UNIT:
            carry = t
            continue
        merged.append(t)
    if carry:
        if merged:
            merged[-1] = f"{merged[-1]} {carry}"
        else:
            merged.append(carry)

    units: list[str] = []
    for t in merged:
        if len(t) > 150 and NOTE_SPLIT.search(t):
            parts = [x.strip() for x in NOTE_SPLIT.split(t) if x.strip()]
            if len(parts) > 1:
                units.extend(parts)
                continue
        units.append(t)
    return units


def sentence_pack(text: str, target: int, cap: int) -> list[str]:
    """超长单元的兜底：按句打包，单句超长整句保留；纯枚举按逗号切。"""
    sents = [s.strip() for s in SENT.split(text) if len(s.strip()) >= 8]
    if len(sents) <= 1:
        if text.count(",") >= 8:  # 纯枚举（国家/币种/参数清单）
            chunks, buf = [], ""
            for c in [x.strip() for x in text.split(",") if x.strip()]:
                if len(buf) + len(c) + 2 > target and buf:
                    chunks.append(buf)
                    buf = c
                else:
                    buf = f"{buf}, {c}" if buf else c
            if buf:
                chunks.append(buf)
            return chunks
        return [text]  # 整句保留
    out, buf = [], ""
    for s in sents:
        if len(buf) + len(s) + 1 <= cap:
            buf = f"{buf} {s}" if buf else s
        else:
            if buf:
                out.append(buf)
            buf = s
        if len(buf) >= target:
            out.append(buf)
            buf = ""
    if buf:
        out.append(buf)
    return out


def accumulate(
    items: list[tuple[str, str | None]],
    target: int,
    cap: int,
    min_piece: int = DEFAULT_MIN_PIECE,
    hard_split: bool = True,
) -> list[tuple[str, str | None]]:
    """[(text, key)] → 累积成块。key 不同不合并（表格行内切用）。

    hard_split=False 时，单个 item 超过 cap **整块保留**（软上限）——表格的一行
    是原子单元，按句切开会把同一行的各列拆散；正文单元仍按句切。
    """
    out: list[tuple[str, str | None]] = []
    buf: list[str] = []
    cur = 0
    cur_key: str | None = None

    def flush() -> None:
        nonlocal buf, cur, cur_key
        if buf:
            out.append((" ".join(buf), cur_key))
        buf, cur, cur_key = [], 0, None

    for text, key in items:
        if len(text) > cap:
            flush()
            if hard_split:
                for piece in sentence_pack(text, target, cap):
                    out.append((piece, key))
            else:
                out.append((text, key))
            continue
        if buf and key != cur_key:
            flush()
        if cur and cur + len(text) > cap:
            flush()
        buf.append(text)
        cur += len(text)
        cur_key = key
        if cur >= target:
            flush()
    flush()

    if len(out) > 1 and len(out[-1][0]) < min_piece and out[-1][1] == out[-2][1]:
        merged = f"{out[-2][0]} {out[-1][0]}"
        out[-2:] = [(merged, out[-2][1])]
    return out


# ---------------------------------------------------------------- 表格


def table_cells(raw: str) -> list[list[str]]:
    rows = TR.findall(raw)
    return [[plain(c) for c in CELL.findall(r)] for r in rows]


def table_cells_raw(raw: str) -> list[list[str]]:
    """原始单元格 HTML（保留 <li>/<div>/<br>，行内切必须用它，不能用纯文本）。"""
    rows = TR.findall(raw)
    return [CELL.findall(r) for r in rows]


def header_line(cells: list[list[str]]) -> str:
    if not cells:
        return ""
    names = [h for h in cells[0] if h]
    return f"表头: {' | '.join(names)}" if names else ""


def render_row(row: list[str], header: list[str], labeled: bool = False) -> str:
    """一行 → 文本。

    2 列：`行键: 值`，第一格本身就是列义，不需要列名。
    ≥3 列：默认只写值——列名由块首的 `表头:` 行按列序给出。逐格加列名会让
    376 字的 `Chargebacks` 表膨胀到 1,544 字（全库 ≥3 列表 +34%）。
    labeled=True 时每格都带列名，只给「行内切」的子块用：那里列序被切断、
    只剩部分格，必须靠列名说明这一格是什么。
    """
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


def cell_subunits(raw_cell: str, target: int, cap: int) -> list[str]:
    """单元格内部按 li/div → br → · → 句 → 逗号 拆；短残片并入相邻单元，不丢。"""
    pieces: list[str] = []
    for block in CELL_SPLIT.split(raw_cell):
        for piece in BR_SPLIT.split(block):
            t = plain(piece).lstrip("·").strip()
            t = re.sub(r"^[-–—]\s+", "", t).strip()
            if t:
                pieces.append(t)

    units: list[str] = []
    carry = ""
    for t in pieces:
        if carry:
            t = f"{carry} {t}"
            carry = ""
        if len(t) < 12:
            carry = t
            continue
        units.append(t)
    if carry:
        if units:
            units[-1] = f"{units[-1]} {carry}"
        else:
            units.append(carry)

    if len(units) <= 1 and units and len(units[0]) > CELL_RISK:
        units = sentence_pack(units[0], target, cap)
    return units


def table_blocks(
    raw: str,
    section_path: str,
    target: int,
    cap: int,
    premise: str = "",
) -> list[dict]:
    """一个 <table> → 若干块 dict（path / body / kind / tier / key）。"""
    cells = table_cells(raw)
    if not cells:
        return []
    header = cells[0]
    body_rows = cells[1:]
    ncols = max(len(r) for r in cells)
    total = len(plain(raw))
    max_cell = max((len(c) for r in cells for c in r), default=0)
    hline = header_line(cells)

    def wrap(row_texts: list[str], path: str, tier: str) -> dict:
        lines = ([hline] if hline else []) + row_texts
        body = "\n".join(lines)
        if premise:
            body = f"(前提: {premise})\n{body}"
        return {"path": path, "body": body, "kind": f"table_{tier}", "tier": tier}

    # A 档：整表一块
    if total <= TABLE_WHOLE:
        rows = [render_row(r, header) for r in body_rows if any(x.strip() for x in r)]
        return [wrap(rows, section_path, "a")]

    # C 档：有单元格超 400，需要行内切
    tier = "c" if max_cell > CELL_RISK else "b"
    raw_cells = table_cells_raw(raw)
    items: list[tuple[str, str | None]] = []
    for ri, row in enumerate(body_rows, start=1):
        if not any(x.strip() for x in row):
            continue
        row_text = render_row(row, header)
        max_in_row = max((len(x) for x in row), default=0)
        # 只有「这一行里真有单元格超过上限」才值得行内切。行总长超限但每格都短，
        # 说明这是一行多列，整行保留即可（软上限），拆开反而把各列拆散。
        if len(row_text) <= cap or max_in_row <= cap:
            items.append((row_text, None))
            continue
        j = max(range(len(row)), key=lambda k: len(row[k]))
        key = row[0].strip() if j != 0 else (header[0].strip() if header else "行")
        long_name = header[j].strip() if j < len(header) else ""
        raw_row = raw_cells[ri] if ri < len(raw_cells) else []
        raw_cell = raw_row[j] if j < len(raw_row) else ""
        # 必须用原始 HTML：li / div / br 是这一层的语义边界，纯文本里它们已经消失
        subs = cell_subunits(raw_cell or row[j], target, cap)
        # 一行只切出一个子项时，把子项名放进 path（`… > Payments Roles > Payments Admin`）；
        # 切出多个子项时只留行键——否则 path 会指向块里并不唯一的那一项。
        labs = [m.group(1).strip() for m in (LABEL.match(x) for x in subs) if m]
        item_key = f"{key} > {labs[0]}" if len(subs) == 1 and labs else key
        for sub in subs:
            # 子块列序已断：子项自带标签（`Payments Admin:`）就不重复，否则补列名
            piece = f"{long_name}: {sub}" if long_name and not LABEL.match(sub) else sub
            # 按列序拼回去：长格子的子块插在它自己的列位上，不把后面的列提到前面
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
    for text, key in accumulate(items, target, cap, hard_split=False):
        path = f"{section_path} > {key}" if key else section_path
        blocks.append(wrap([text], path, tier))
    return blocks


def premise_of(text: str, limit: int = 90) -> str:
    """从表前正文里取最近的一句前提句，压到 ≤limit 字。

    只认强触发（before you begin / you must / only available / requires …）。
    表格导语（`The below …`、`Click … to check`）和营销语（`You can …`、`We recommend`）
    一律跳过——早期版本用「available in」这类弱触发，20 条里混进 5 条导语。
    标签前缀（`Before you begin:`）剥掉，避免 `(前提: Before you begin: …)` 两层冒号。
    """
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
            # 优先在逗号/分号处截断，避免把 "…verify your YouTube" 这类半句当前提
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


def join(*xs: str) -> str:
    return " > ".join(x for x in xs if x)


def article_chunks(
    art: dict,
    target: int = DEFAULT_TARGET,
    cap: int = DEFAULT_CAP,
) -> list[dict]:
    aid = str(art.get("id") or art.get("article_id") or "")
    title = (art.get("title") or "").strip()
    body_html = art.get("html_content") or ""
    if not plain(body_html):
        # 29 篇的 html_content 是空壳，正文只在 contents（Markdown）里
        body_html = md_plain(art.get("contents") or "")
    body_plain = plain(body_html)
    if not body_plain or body_plain.lower() == title.lower():
        # 空壳 + contents 只有标题：没有可检索内容，不产块（29 篇）
        return []
    out: list[dict] = []

    def emit(path: str, body: str, kind: str, sec_len: int = 0, **extra) -> None:
        body = body.strip()
        if not body:
            return
        rec = {
            "article_id": aid,
            "seq": len(out),
            "path": path,
            "kind": kind,
            "section_len": sec_len,
            "text": f"[{path}] {body}" if path else body,
            "body": body,
        }
        rec.update(extra)
        out.append(rec)

    def run_segment(path: str, seg_html: str, kind: str) -> None:
        """一段：文本按单元累积，表格走表格规则。"""
        last_text = ""
        # 阈值只看正文：表格另走表格规则，不该把一篇短文顶过 1,500 字上限
        prose_len = len(plain(TABLE.sub(" ", seg_html)))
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
            if kind == "whole":
                if prose_len <= NOHEAD_WHOLE:
                    emit(path, " ".join(units), "whole", prose_len)
                else:
                    for text, _ in accumulate([(u, None) for u in units], target, cap):
                        emit(path, text, "nohead", prose_len)
                continue
            for text, _ in accumulate([(u, None) for u in units], target, cap):
                emit(path, text, kind, prose_len)

    heads = [(m.start(), m.end(), int(m.group(1)), plain(m.group(2))) for m in HEAD.finditer(body_html)]
    if not heads:
        parts = split_tables(body_html)
        prose = " ".join(x for typ, raw in parts if typ == "text" for x in [plain(raw)] if x)
        if prose and len(prose) <= NOHEAD_WHOLE:
            # 无标题短文：正文（去掉表格）合并成一块，表格各自成块。
            # 不合并的话，表格前后的残句会变成几十字的碎块。
            emit(title, prose, "whole", len(prose))
            for i, (typ, raw) in enumerate(parts):
                if typ != "table":
                    continue
                before = " ".join(plain(q) for t2, q in parts[:i] if t2 == "text")
                for b in table_blocks(raw, title, target, cap, premise_of(before)):
                    emit(b["path"], b["body"], b["kind"], len(prose), table_tier=b["tier"])
        else:
            run_segment(title, body_html, "whole")
        return out

    if heads[0][0] > 0:
        run_segment(title, body_html[: heads[0][0]], "intro")

    i = 0
    while i < len(heads):
        start, end, lvl, htxt = heads[i]
        if lvl in (3, 4):  # 不在 h2 下的子节（h3 全库仅 3 个）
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
                        # 导语里带表格：表格属于 h2 这一级，并进 h4 会让它挂错 path
                        run_segment(join(title, cur_h2), pre, "section")
                    else:
                        seg = pre + seg
                run_segment(join(title, cur_h2, htxt4), seg, f"h{klvl}")
        i = j
    return out


def build_chunks(
    kb: dict[str, dict],
    target: int = DEFAULT_TARGET,
    cap: int = DEFAULT_CAP,
) -> list[dict]:
    chunks: list[dict] = []
    for aid, art in kb.items():
        chunks.extend(article_chunks({**art, "id": aid}, target, cap))
    return chunks


def index_by_article(chunks: list[dict]) -> dict[str, list[int]]:
    idx: dict[str, list[int]] = {}
    for i, c in enumerate(chunks):
        idx.setdefault(c["article_id"], []).append(i)
    return idx


def load_kb(path: Path) -> dict[str, dict]:
    kb: dict[str, dict] = {}
    with path.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            kb[str(r["id"])] = r
    return kb


# ---------------------------------------------------------------- CLI


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kb", default=str(RAW / "wix_kb_corpus.jsonl"))
    ap.add_argument("--out", default="", help="块清单 jsonl 输出路径")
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

    if args.stats:
        lens = sorted(len(c["body"]) for c in chunks)
        n = len(lens)
        q = lambda p: lens[min(n - 1, int(n * p))]
        by_kind: dict[str, int] = {}
        for c in chunks:
            by_kind[c["kind"]] = by_kind.get(c["kind"], 0) + 1
        tiers = {k: by_kind.get(f"table_{k}", 0) for k in "abc"}
        print(f"文章 {len(kb)} 篇 → 块 {n}（target={args.target} cap={args.cap}）")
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
            (300, 400, "300-400"),
            (400, 100000, ">400"),
        ]:
            c = sum(1 for x in lens if lo <= x < hi)
            print(f"  {name:8s} {c:6d} ({100*c/n:5.1f}%)")
        print(f"  表格块按档: a={tiers['a']} b={tiers['b']} c={tiers['c']}")
        total_chars = sum(len(art.get("contents") or "") for art in kb.values())
        kept = sum(len(c["body"]) for c in chunks)
        print(f"  正文字符覆盖 {kept:,} / {total_chars:,} = {100*kept/total_chars:.1f}%")
        print(f"  估算 embedding token ≈ {kept//4/1e6:.2f}M")

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as f:
            for i, c in enumerate(chunks):
                f.write(json.dumps({"idx": i, **c}, ensure_ascii=False) + "\n")
        print(f"块清单已写入 {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
