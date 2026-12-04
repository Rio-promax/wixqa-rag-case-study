"""离线探针：切分单元 × 喂入方式，哪种组合真的有用。

不花钱、不调 API。Wix 的标题层级是 h2 → h4（h3 全库只有 3 个）。

- 检索单元：h2 叶子 / h4 叶子 / 只索引 h4 标题（heading-only）
- 喂入方式：原地块 / 向上取父 h2 节 / 文章前 N 字

用法：python src/probe_structure_chunks.py
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402
from corpus import chunk_articles, load_qa, tokenize  # noqa: E402

TAG = re.compile(r"<[^>]+>")
WS = re.compile(r"\s+")
STOP = set(
    "the a an to how do i my me in of and on for is are can you your with what it this that be or at from "
    "when where which there their not no if by as we our us so than then them they he she his her".split()
)


def plain(s: str) -> str:
    return WS.sub(" ", TAG.sub(" ", s)).strip()


def _qtokens(q: str) -> set[str]:
    return {t for t in tokenize(q) if t not in STOP and len(t) > 1}


@dataclass
class Leaf:
    article_id: str
    path: str
    text: str  # 进向量库的文本
    body: str  # 命中后原地喂的正文
    parent: str  # 向上取一级（父 h2 节）的正文


def load_kb_raw() -> dict[str, dict]:
    path = C.RAW_DIR / "wix_kb_corpus.jsonl"
    rows = [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]
    return {
        str(r["id"]): {
            "url": r.get("url", ""),
            "contents": (r.get("contents") or "").strip(),
            "article_type": r.get("article_type", "article"),
            "title": r.get("title", ""),
            "html_content": r.get("html_content") or "",
        }
        for r in rows
    }


def _split_sent(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def pack_sent(text: str, cap: int = 1000, overlap: int = 100) -> list[str]:
    """按句子边界打包到 cap 字符，不切断句子；单句超长才硬切。"""
    out, buf = [], ""
    for s in _split_sent(text):
        if len(s) > cap:
            if buf:
                out.append(buf)
                buf = ""
            step = max(1, cap - overlap)
            for i in range(0, len(s), step):
                out.append(s[i : i + cap])
            continue
        if len(buf) + len(s) + 1 <= cap:
            buf = f"{buf} {s}" if buf else s
        else:
            out.append(buf)
            buf = s
    if buf:
        out.append(buf)
    return out


REC_SEPS = ["\n\n", "\n", ". ", "! ", "? ", "; ", ", ", " "]


def _atoms(text: str, cap: int, seps: list[str]) -> list[str]:
    """按分隔符优先级递归拆到 <=cap 的原子片段（分隔符保留在片段尾部）。"""
    if len(text) <= cap:
        return [text] if text.strip() else []
    for i, sep in enumerate(seps):
        if sep not in text:
            continue
        out: list[str] = []
        for p in text.split(sep):
            if not p.strip():
                continue
            out.extend(_atoms(p + sep, cap, seps[i + 1 :]))
        if out:
            return out
    return [text[i : i + cap] for i in range(0, len(text), cap)]


def _snap(boundary: str) -> str:
    """把 overlap 的回退位置对齐到句末，避免半句开头。"""
    for m in re.finditer(r"[.!?]\s", boundary):
        return boundary[m.end() :]
    return boundary


def recursive_split(text: str, cap: int = 1000, overlap: int = 100,
                    max_pieces: int = 6) -> list[str]:
    """递归分块：段落 → 换行 → 句 → 分号 → 逗号 → 硬切。

    - 块不超过 cap（含 overlap 后仍不超）
    - overlap 只在本节内部回退，且对齐句边界
    - 超过 max_pieces 时保留前 max_pieces-1 块 + 尾块（尾部常是 Notes / 限制条件）
    """
    if len(text) <= cap:
        return [text] if text.strip() else []
    atoms = _atoms(text, cap, REC_SEPS)
    chunks: list[str] = []
    buf = ""
    for a in atoms:
        if len(buf) + len(a) <= cap:
            buf += a
            continue
        if buf.strip():
            chunks.append(buf)
        tail = _snap(buf[-overlap:]) if overlap and buf else ""
        buf = tail + a if len(tail) + len(a) <= cap else a
    if buf.strip():
        chunks.append(buf)
    chunks = [c.strip() for c in chunks if c.strip()]
    if len(chunks) > max_pieces:
        chunks = chunks[: max_pieces - 1] + [chunks[-1]]
    return chunks


def build_leaves(kb, level: str = "h2", heading_only: bool = False, cap: int = 1200,
                 split_long: bool = False, overlap: int = 100) -> list[Leaf]:
    """level=h2：只在 h2 切；level=h4：h2 内再按 h4 切。

    split_long=True 时，超过 cap 的小节按句子边界切成多块，共享同一父节（父节正文存进 parent）。
    """
    leaves: list[Leaf] = []
    for aid, art in kb.items():
        title = (art.get("title") or "").strip()
        html = art.get("html_content") or ""
        if "<h2" not in html.lower():
            body = art["contents"]
            leaves.append(Leaf(aid, title, f"[{title}] {body}"[:cap], body[:cap], body[:cap]))
            continue
        for sec in re.split(r"(?=<h2)", html, flags=re.I):
            if not sec.strip():
                continue
            h2m = re.match(r"<h2[^>]*>(.*?)</h2>", sec, re.S | re.I)
            h2 = plain(h2m.group(1)) if h2m else ""
            sec_body = plain(sec)
            if not sec_body:
                continue
            path2 = " > ".join(x for x in (title, h2) if x)
            if level == "h2":
                if split_long:
                    prefix = f"[{path2}] "
                    body_cap = max(200, cap - len(prefix))
                    for piece in recursive_split(sec_body, body_cap, overlap):
                        leaves.append(Leaf(aid, path2, prefix + piece, piece, sec_body))
                else:
                    leaves.append(Leaf(aid, path2, f"[{path2}] {sec_body}"[:cap], sec_body[:cap], sec_body[:cap]))
                continue
            subs = [s for s in re.split(r"(?=<h4)", sec, flags=re.I) if s.strip()]
            for sub in subs:
                h4m = re.match(r"<h4[^>]*>(.*?)</h4>", sub, re.S | re.I)
                h4 = plain(h4m.group(1)) if h4m else ""
                body = plain(sub)
                if not body:
                    continue
                path4 = " > ".join(x for x in (path2, h4) if x)
                text = f"[{path4}]" if heading_only else f"[{path4}] {body}"
                leaves.append(Leaf(aid, path4, text[:cap], body[:cap], sec_body[:cap]))
    return leaves


def scores_matrix(chunks, queries):
    from rank_bm25 import BM25Okapi

    bm25 = BM25Okapi([tokenize(c.text) for c in chunks])
    return [bm25.get_scores(tokenize(q)) for q in queries]


def eval_hit(chunks, qs, k: int = 10):
    import numpy as np

    rows = scores_matrix(chunks, [q["question"] for q in qs])
    any_hit = all_hit = 0
    for q, s in zip(qs, rows):
        s = np.asarray(s, dtype="float64")
        order = s.argsort()[::-1]
        best: dict[str, float] = {}
        for i in order:
            aid = chunks[i].article_id
            if aid not in best:
                best[aid] = s[i]
            if len(best) >= k:
                break
        gold = set(q["article_ids"])
        any_hit += bool(gold & set(best))
        all_hit += gold <= set(best)
    n = len(qs)
    return any_hit / n, all_hit / n


def _seen(sentence: str, ctx: set[str], thr: float = 0.5) -> bool:
    t = _qtokens(sentence)
    return bool(t) and len(t & ctx) / len(t) >= thr


def eval_visible(chunks, qs, mode: str = "body", budget: int = 3000):
    """答案句可见率（Context Recall 的廉价代理）。

    mode=body：命中的块原地喂
    mode=parent：命中的块向上取父 h2 节整节喂（超预算则落回原地块）
    """
    import numpy as np

    rows = scores_matrix(chunks, [q["question"] for q in qs])
    total, n = 0.0, 0
    for q, s in zip(qs, rows):
        ans = (q.get("answer") or "").strip()
        gold = set(q["article_ids"])
        if not ans or not gold:
            continue
        s = np.asarray(s, dtype="float64")
        order = s.argsort()[::-1]
        parts, used = [], 0
        for i in order[:800]:
            c = chunks[i]
            if c.article_id not in gold:
                continue
            t = c.parent if mode == "parent" else c.body
            if used + len(t) > budget:
                t = c.body
            if used + len(t) > budget:
                continue
            parts.append(t)
            used += len(t)
            if used >= budget * 0.9:
                break
        ctx_text = " ".join(parts)
        ctx = set(tokenize(ctx_text))
        sents = [x for x in re.split(r"(?<=[.!?])\s+", ans) if len(x) > 20]
        if not sents:
            continue
        n += 1
        total += sum(1 for x in sents if _seen(x, ctx)) / len(sents)
    return total / max(1, n), n


def eval_visible_prefix(qs, kb_simple, chars: int):
    """对照：不检索，直接把金标文章前 chars 字全塞进去（现行做法的上界）。"""
    total, n = 0.0, 0
    for q in qs:
        ans = (q.get("answer") or "").strip()
        gold = [a for a in q["article_ids"] if a in kb_simple]
        if not ans or not gold:
            continue
        ctx = set(tokenize(" ".join(kb_simple[a]["contents"][:chars] for a in gold)))
        sents = [x for x in re.split(r"(?<=[.!?])\s+", ans) if len(x) > 20]
        if not sents:
            continue
        n += 1
        total += sum(1 for x in sents if _seen(x, ctx)) / len(sents)
    return total / max(1, n), n


def main() -> None:
    kb = load_kb_raw()
    qs = load_qa("expertwritten")
    kb_simple = {
        k: {"url": v["url"], "contents": v["contents"], "article_type": v["article_type"]}
        for k, v in kb.items()
    }
    print(f"文章 {len(kb)} 篇 | 题 {len(qs)} 道\n")

    base_chunks = chunk_articles(kb_simple, size=C.CHUNK_SIZE, overlap=C.CHUNK_OVERLAP)
    base_leaves = [Leaf(c.article_id, "", c.text, c.text, c.text) for c in base_chunks]
    variants = {
        "字数切 1000/150": base_leaves,
        "h2 叶子": build_leaves(kb, "h2"),
        "h4 叶子": build_leaves(kb, "h4"),
        "h4 只索引标题": build_leaves(kb, "h4", heading_only=True),
    }

    arts = sorted(len(v["contents"]) for v in kb.values())
    print(f"基线（文章前 1000 字）：能整篇喂入 {sum(1 for L in arts if L <= 1000)/len(arts):.1%}\n")

    print(f"{'方案':<16}{'块数':>8}{'中位块长':>9}{'hit@10':>8}{'全命中':>8}{'可见率(原地)':>12}{'可见率(父节)':>12}")
    for name, chunks in variants.items():
        lens = sorted(len(c.text) for c in chunks)
        h_any, h_all = eval_hit(chunks, qs)
        v_body, n = eval_visible(chunks, qs, "body")
        v_par, _ = eval_visible(chunks, qs, "parent")
        print(
            f"{name:<16}{len(chunks):>8}{lens[len(lens)//2]:>9}{h_any:>8.3f}{h_all:>8.3f}{v_body:>12.3f}{v_par:>12.3f}"
        )
    print(f"\n（可见率样本 n={n}，金标答案句在上下文里能找到 ≥50% 实词的比例）")
    for c in (1000, 3000, 6000):
        v, _ = eval_visible_prefix(qs, kb_simple, c)
        print(f"  对照｜金标文章前 {c} 字（不检索）: {v:.3f}")


if __name__ == "__main__":
    main()
