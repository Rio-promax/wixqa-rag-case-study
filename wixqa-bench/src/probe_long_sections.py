"""长 h2 小节怎么办：先量清楚「超过 1000 字的那部分里到底有没有答案」。

三个问题：
1. 命中即可的小节，有多少本身超过 1000 字
2. 那些超长小节里，答案相关内容落在节内什么位置（开头 / 中段 / 结尾）
3. 按句子边界切成 ≤1000 字，平均需要几块

用法：python src/probe_long_sections.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from corpus import load_qa, tokenize  # noqa: E402
from probe_structure_chunks import _qtokens, load_kb_raw, plain  # noqa: E402


def h2_sections(art):
    h = art.get("html_content") or ""
    if "<h2" not in h.lower():
        return [(art.get("title", ""), art["contents"])]
    out = []
    for sec in re.split(r"(?=<h2)", h, flags=re.I):
        if not sec.strip():
            continue
        m = re.match(r"<h2[^>]*>(.*?)</h2>", sec, re.S | re.I)
        out.append((plain(m.group(1)) if m else "", plain(sec)))
    return out


def split_sent(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def pack_sentences(sents: list[str], cap: int = 1000, overlap: int = 0) -> list[str]:
    """按句子边界贪心打包到 cap 字符，不切断句子。"""
    out, buf = [], ""
    for s in sents:
        if len(s) > cap:  # 单句超长，硬切
            if buf:
                out.append(buf)
                buf = ""
            for i in range(0, len(s), cap - overlap):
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


def main() -> None:
    kb = load_kb_raw()
    qs = load_qa("expertwritten")

    hits = []  # (section_len, best_offset, section_text, answer_tokens)
    for q in qs:
        at = _qtokens(q["answer"] or "")
        if not at:
            continue
        best = None
        for aid in q["article_ids"]:
            art = kb.get(aid)
            if not art:
                continue
            for head, body in h2_sections(art):
                t = _qtokens(body)
                if not t:
                    continue
                ov = len(at & t) / len(at)
                if best is None or ov > best[0]:
                    best = (ov, body, at)
        if best:
            hits.append(best)

    lens = sorted(len(b[1]) for b in hits)
    n = len(lens)
    print(f"命中即可的 h2 小节（n={n}）")
    print(f"  长度 中位 {lens[n//2]} / p75 {lens[int(.75*(n-1))]} / p90 {lens[int(.9*(n-1))]} / max {lens[-1]}")
    for th in (1000, 1500, 3000):
        c = sum(1 for L in lens if L > th)
        print(f"  >{th} 字: {c} ({c/n:.1%})")

    # 超长小节里，答案句最匹配的位置落在节内哪个位置
    buckets = {"前 1/4": 0, "1/4-1/2": 0, "1/2-3/4": 0, "后 1/4": 0}
    blocks_needed = []
    for _, body, at in hits:
        if len(body) <= 1000:
            continue
        sents = split_sent(body)
        off, best_off, best_sc = 0, 0, -1.0
        for s in sents:
            t = _qtokens(s)
            sc = len(t & at) / max(1, len(t))
            if sc > best_sc:
                best_sc, best_off = sc, off
            off += len(s) + 1
        frac = best_off / max(1, len(body))
        key = "前 1/4" if frac < 0.25 else "1/4-1/2" if frac < 0.5 else "1/2-3/4" if frac < 0.75 else "后 1/4"
        buckets[key] += 1
        blocks_needed.append(len(pack_sentences(sents, 1000)))

    total = sum(buckets.values())
    print(f"\n超 1000 字的小节（n={total}）里，答案最匹配句的位置：")
    for k, v in buckets.items():
        print(f"  {k:<10}{v:>4}  ({v/max(1,total):.0%})")
    bn = sorted(blocks_needed)
    print(f"\n按句子切成 ≤1000 字后需要块数：中位 {bn[len(bn)//2]} / 最大 {max(bn)}")
    print(f"平均 {sum(bn)/max(1,len(bn)):.2f} 块")


if __name__ == "__main__":
    main()
