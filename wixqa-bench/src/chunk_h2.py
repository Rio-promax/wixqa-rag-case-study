"""h2 结构切分（纯标准库，不依赖 numpy / openai）。

规则（2026-11-20 定版）：

- 有 h2 的文章：按 h2 整节切
    · 单节 <= threshold(1500) → 整节成一块，不切
    · 单节 >  threshold      → 按句子边界打包，每块 <= cap(800)
- 无 h2 的文章：整篇当一个"节"，走同一套判断
    · 全文 <= threshold → 整篇成一块
    · 全文 >  threshold → 按句子打包，每块 <= cap

喂入规则（由 expand_neighbors 提供）：
    命中块若有同文章的相邻块（上一块 / 下一块），一并喂入；单块文章不扩展。

用法：
    python src/chunk_h2.py --stats
    python src/chunk_h2.py --out data/cache/chunks_h2_800_1500.jsonl
"""
from __future__ import annotations

import argparse
import json
import re
import statistics as st
import sys
from pathlib import Path

TAG = re.compile(r"<[^>]+>")
WS = re.compile(r"\s+")
SENT = re.compile(r"(?<=[.!?])\s+")
H2_SPLIT = re.compile(r"(?=<h2)", re.I)
H2_HEAD = re.compile(r"<h2[^>]*>(.*?)</h2>", re.S | re.I)

DEFAULT_CAP = 800
DEFAULT_THRESHOLD = 1500

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"


def plain(html: str) -> str:
    return WS.sub(" ", TAG.sub(" ", html)).strip()


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in SENT.split(text) if s.strip()]


def pack_sentences(text: str, cap: int = DEFAULT_CAP) -> list[str]:
    """句边界贪心打包：只在句子之间断开，单句超长才按 cap 硬切。

    1600 字的一段 → 两块 800，不会出现 20 字一块的碎片。
    """
    out: list[str] = []
    buf = ""
    for s in split_sentences(text):
        if len(s) > cap:
            if buf:
                out.append(buf)
                buf = ""
            for i in range(0, len(s), cap):
                piece = s[i : i + cap].strip()
                if piece:
                    out.append(piece)
            continue
        if len(buf) + len(s) + 1 <= cap:
            buf = f"{buf} {s}" if buf else s
        else:
            out.append(buf)
            buf = s
    if buf:
        out.append(buf)
    return out


def _emit(aid: str, seq: int, path: str, body: str, kind: str, sec_len: int) -> dict:
    """一块：text 进向量（带标题前缀），body 进上下文（不带前缀）。"""
    return {
        "article_id": aid,
        "seq": seq,
        "path": path,
        "kind": kind,
        "section_len": sec_len,
        "text": f"[{path}] {body}" if path else body,
        "body": body,
    }


def article_chunks(
    art: dict,
    threshold: int = DEFAULT_THRESHOLD,
    cap: int = DEFAULT_CAP,
    whole: bool = False,
) -> list[dict]:
    """单篇文章 → 块列表（seq 从 0 递增，同文章内有序）。

    whole=True 时忽略 h2，整篇一块（对照组用）。
    """
    aid = str(art.get("id") or art.get("article_id") or "")
    title = (art.get("title") or "").strip()
    html = art.get("html_content") or ""
    contents = (art.get("contents") or "").strip()
    out: list[dict] = []

    def add(path: str, body: str, kind: str, sec_len: int) -> None:
        body = body.strip()
        if not body:
            return
        if sec_len > threshold:
            for piece in pack_sentences(body, cap):
                out.append(_emit(aid, len(out), path, piece, kind, sec_len))
        else:
            out.append(_emit(aid, len(out), path, body, kind, sec_len))

    if whole:
        if contents:
            out.append(_emit(aid, 0, title, contents, "whole", len(contents)))
        return out
    if "<h2" not in html.lower():
        add(title, contents, "whole", len(contents))
        return out

    for sec in H2_SPLIT.split(html):
        if not sec.strip():
            continue
        h2m = H2_HEAD.match(sec)
        body = plain(sec)
        if not body:
            continue
        if not h2m:  # 第一个 h2 之前：文章导语，单独成块
            add(title, body, "intro", len(body))
            continue
        h2 = plain(h2m.group(1))
        add(" > ".join(x for x in (title, h2) if x), body, "section", len(body))
    return out


def build_chunks(
    kb: dict[str, dict],
    threshold: int = DEFAULT_THRESHOLD,
    cap: int = DEFAULT_CAP,
    whole: bool = False,
) -> list[dict]:
    chunks: list[dict] = []
    for aid, art in kb.items():
        art = {**art, "id": aid}
        chunks.extend(article_chunks(art, threshold, cap, whole))
    return chunks


def index_by_article(chunks: list[dict]) -> dict[str, list[int]]:
    idx: dict[str, list[int]] = {}
    for i, c in enumerate(chunks):
        idx.setdefault(c["article_id"], []).append(i)
    return idx


def expand_neighbors(
    chunks: list[dict],
    i: int,
    radius: int = 1,
    budget: int | None = None,
) -> list[int]:
    """命中块 i → 同文章的 [前 radius 块, 自己, 后 radius 块]（按顺序）。

    单块文章只有自己；budget 给定时从中心向外加，超预算就停。
    """
    seqs = index_by_article(chunks)[chunks[i]["article_id"]]
    pos = seqs.index(i)
    picked = [i]
    for d in range(1, radius + 1):
        for j in (pos - d, pos + d):
            if 0 <= j < len(seqs):
                picked.append(seqs[j])
    picked = [i] + [x for x in picked if x != i]  # 自身优先
    if budget is None:
        return sorted(picked)
    out, used = [], 0
    for x in [i] + [x for x in picked if x != i]:
        n = len(chunks[x]["body"])
        if used + n > budget and out:
            continue
        out.append(x)
        used += n
    return sorted(out)


def load_kb(path: Path) -> dict[str, dict]:
    kb: dict[str, dict] = {}
    with path.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            kb[str(r["id"])] = r
    return kb


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kb", default=str(RAW / "wix_kb_corpus.jsonl"))
    ap.add_argument("--out", default="", help="块清单 jsonl 输出路径")
    ap.add_argument("--cap", type=int, default=DEFAULT_CAP)
    ap.add_argument("--threshold", type=int, default=DEFAULT_THRESHOLD)
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--whole", action="store_true", help="忽略 h2，整篇一块（对照组）")
    args = ap.parse_args()

    kb = load_kb(Path(args.kb))
    chunks = build_chunks(kb, args.threshold, args.cap, args.whole)

    if args.stats:
        lens = sorted(len(c["body"]) for c in chunks)
        multi = {a for a, ix in index_by_article(chunks).items() if len(ix) > 1}
        by_kind: dict[str, int] = {}
        for c in chunks:
            by_kind[c["kind"]] = by_kind.get(c["kind"], 0) + 1
        print(f"文章 {len(kb)} 篇 → 块 {len(chunks)}")
        print(f"  cap={args.cap} threshold={args.threshold}")
        for k, v in sorted(by_kind.items()):
            print(f"  {k:8s} {v}")
        print(f"  块长 p50={lens[len(lens)//2]} p90={lens[int(len(lens)*.9)]} "
              f"p99={lens[int(len(lens)*.99)]} max={lens[-1]} mean={int(st.mean(lens))}")
        print(f"  会产生邻块的文章 {len(multi)} 篇 ({len(multi)/len(kb):.1%})")
        print(f"  估算 embedding token ≈ {sum(lens)//4/1e6:.2f}M")

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as f:
            for i, c in enumerate(chunks):
                f.write(json.dumps({"idx": i, **c}, ensure_ascii=False) + "\n")
        print(f"块清单已写入 {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
