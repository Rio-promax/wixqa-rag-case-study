"""B1：0056/0181 的 R38-B / R39 完整输入差异 + 逐条证据清单（盲核基准）。

只读两份历史 ctx 缓存、两份最终 jsonl、金标；不调用模型，不改历史文件。
输出：
  runs/41_offline_penalty_diag/badcase_input_diff.md
  runs/41_offline_penalty_diag/evidence_checklist.md
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "runs" / "41_offline_penalty_diag"
CTX = {
    "R38-B": ROOT / "data/cache/ctx_v4_7_compact_struct_p60v2.jsonl",
    "R39": ROOT / "data/cache/ctx_v4_8_anchor_struct_p60v2.jsonl",
}
RUNS = {
    "R38-B": ROOT / "runs/38_p60v2_ab/armB_v4_7_struct_final.jsonl",
    "R39": ROOT / "runs/39_v4_8_anchor_struct_p60v2/v4_8_anchor_struct.jsonl",
}
QIDS = ["expertwritten-0056", "expertwritten-0181"]
SEP = "===========================\n"
DOC_HEAD = re.compile(r"^\[Doc\s+\d+\]\s*([^\n]*)\n")

CHECKLIST = {
    "expertwritten-0056": [
        ("E1", "可建任意多站点/多用途", ["as many as you need", "as many as you want", "multiple businesses"]),
        ("E2", "免费站点存在上限", ["limit of free sites", "free sites you can have"]),
        ("E3", "把旧站移入 Trash", ["move old sites to trash", "move sites to trash", "move unused sites to Trash"]),
        ("E4", "升级为 Premium", ["upgrade your sites to Premium", "upgrade them to Premium"]),
        ("E5", "免费站无限（答案声称）", ["unlimited free", "unlimited sites", "as many free sites"]),
        ("E6", "50 个工作区是「达到 50 后不能再建」而非「最多可加入 50」", ["50 workspaces", "50 workspace"]),
        ("E7", "Premium/Studio 计划只覆盖一个站点", ["valid for a single site only", "applies to one site", "one site only"]),
        ("E8", "每个站点单独管理", ["managed separately", "manage each site separately"]),
    ],
    "expertwritten-0181": [
        ("F1", "完整 Search Console 步骤：输入域名→回车→点 Test Live URL", ["Click Test Live URL", "click Test Live URL"]),
        ("F2", "完整 URL 含 https://www", ["including \"https://www\"", "including https://www", "full URL"]),
        ("F3", "Warning 可能需要关注但不必然表示未索引/需行动", ["Warning: These statuses", "warnings don't necessarily", "Warnings may not"]),
        ("F4", "Error 阻止索引且需修正，附具体错误链接", ["Error: Google does not index", "Errors prevent indexing", "specific errors"]),
        ("F5", "live test 的 available 不等于已索引", ["does not guarantee", "doesn't guarantee", "eligible for indexing"]),
        ("F6", "Request Indexing 进入优先抓取队列", ["priority-based crawl queue", "Request Indexing"]),
        ("F7", "旧 noindex / Sitemaps Last read 超一月可能过期", ["Last read", "older version", "over a month"]),
    ],
}


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.open(encoding="utf-8") if x.strip()]


def strip_item(text: str, idx: int) -> tuple[str, str]:
    s = text
    if idx == 0 and SEP in s:
        s = s.split(SEP, 1)[1]
    m = DOC_HEAD.match(s)
    title = m.group(1).strip() if m else ""
    if m:
        s = s[m.end():]
    tail = f"\n[/Doc {idx + 1}]"
    if s.endswith(tail):
        s = s[:-len(tail)]
    return title, s.strip()


def docs_of(row: dict) -> list[dict]:
    out = []
    for i, it in enumerate(row["items"]):
        title, body = strip_item(it["text"], i)
        out.append({
            "rank": i + 1, "aid": it["article_id"], "title": title,
            "body": body, "body_chars": len(body),
            "full_text": it["text"],
            "overview": SEP in it["text"] and it["text"].startswith("=== Candidate Documents ==="),
            "ends_with": f"[/Doc {i + 1}]" in it["text"][-20:],
            "sep_count": it["text"].count("\n...\n"),
        })
    return out


def snip(text: str, needle: str, b: int = 130, a: int = 200) -> str:
    i = text.lower().find(needle.lower())
    if i < 0:
        return ""
    return re.sub(r"\s+", " ", text[max(0, i - b): i + len(needle) + a]).strip()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    caches = {t: {r["qid"]: r for r in load_jsonl(p)} for t, p in CTX.items()}
    runs = {t: {r["qid"]: r for r in load_jsonl(p)} for t, p in RUNS.items()}

    L: list[str] = ["# B1：0056 / 0181 两轮完整输入差异", ""]
    C: list[str] = ["# 逐题证据清单（盲核基准；先于新答案固定）", ""]
    for qid in QIDS:
        L.append(f"## {qid} — {runs['R38-B'][qid]['question']}")
        L.append("")
        db = {t: docs_of(caches[t][qid]) for t in CTX}
        rb = {t: runs[t][qid] for t in RUNS}
        L.append("| 项 | R38-B | R39 |")
        L.append("|---|---|---|")
        L.append(f"| prompt_chars（= sum len(contexts[].text)） | {rb['R38-B']['prompt_chars']} | {rb['R39']['prompt_chars']} |")
        L.append(f"| 文档数 | {len(db['R38-B'])} | {len(db['R39'])} |")
        L.append(f"| 目录在 Doc1 | {db['R38-B'][0]['overview']} | {db['R39'][0]['overview']} |")
        L.append(f"| `...` 区间分隔符总数 | {sum(d['sep_count'] for d in db['R38-B'])} | {sum(d['sep_count'] for d in db['R39'])} |")
        L.append(f"| 模型 / 评委 / judge_samples | {rb['R38-B']['model']} / {rb['R38-B']['judge_model']} / {rb['R38-B']['judge_samples']} | "
                 f"{rb['R39']['model']} / {rb['R39']['judge_model']} / {rb['R39']['judge_samples']} |")
        L.append(f"| prompt_mode / max_tokens / thinking（记录值） | {rb['R38-B']['config']['prompt_mode']} / "
                 f"{rb['R38-B']['config']['max_tokens']} / {rb['R38-B']['config']['thinking']} | "
                 f"{rb['R39']['config']['prompt_mode']} / {rb['R39']['config']['max_tokens']} / {rb['R39']['config']['thinking']} |")
        L.append("")
        L.append("### 排序与逐篇正文")
        L.append("")
        L.append("| 排名 | R38-B article_id / 标题 / 正文字数 | R39 article_id / 标题 / 正文字数 | 正文逐字相同 |")
        L.append("|---:|---|---|---|")
        for i in range(max(len(db['R38-B']), len(db['R39']))):
            a = db['R38-B'][i] if i < len(db['R38-B']) else None
            b = db['R39'][i] if i < len(db['R39']) else None
            sa = f"{a['aid'][:8]} / {a['title'][:44]} / {a['body_chars']}c" if a else "—"
            sb = f"{b['aid'][:8]} / {b['title'][:44]} / {b['body_chars']}c" if b else "—"
            same = "是" if a and b and a["body"] == b["body"] else ("否" if a and b else "—")
            L.append(f"| {i + 1} | {sa} | {sb} | {same} |")
        L.append("")
        L.append("### 文档边界与重排")
        L.append("")
        a_order = [d["aid"][:8] for d in db["R38-B"]]
        b_order = [d["aid"][:8] for d in db["R39"]]
        L.append(f"- R38-B 顺序: {' → '.join(a_order)}")
        L.append(f"- R39 顺序:    {' → '.join(b_order)}")
        moved = [(x, a_order.index(x) + 1, b_order.index(x) + 1) for x in b_order if a_order.index(x) + 1 != b_order.index(x) + 1]
        L.append(f"- 变动文档 {len(moved)} 篇: {moved}")
        L.append("- 两轮均使用 `=== Candidate Documents ===` 目录 + `[Doc i] ... [/Doc i]` 包裹；目录与边界不占 20,000 正文预算。")
        L.append("")
        L.append("### 逐篇正文变化（截断/扩展）")
        L.append("")
        bmap = {d["aid"]: d for d in db["R39"]}
        for d in db["R38-B"]:
            e = bmap.get(d["aid"])
            if not e or d["body"] == e["body"]:
                continue
            L.append(f"- Doc {d['rank']}→{e['rank']} {d['aid'][:8]} {d['body_chars']}c → {e['body_chars']}c；"
                     f"`...` {d['sep_count']}→{e['sep_count']}")
            bsent = set(re.split(r"(?<=[.!?:])\s+|\n+", d["body"]))
            esent = set(re.split(r"(?<=[.!?:])\s+|\n+", e["body"]))
            gone = [s[:170] for s in list(bsent - esent)[:2] if len(s) > 30]
            if gone:
                L.append("  - 失去: " + " / ".join(gone))
        L.append("")

        # ---------- 盲核清单 ----------
        C.append(f"## {qid}")
        C.append(f"- 问题：{rb['R38-B']['question']}")
        C.append(f"- 金标：{rb['R38-B']['gold_answer']}")
        C.append("- 下列「可见」只依据两份历史 ctx 的逐字文本；与新答案无关。")
        C.append("")
        C.append("| 编号 | 证据点 | R38-B 可见位置 | R39 可见位置 | 关键逐字片段 |")
        C.append("|---|---|---|---|---|")
        for eid, desc, needles in CHECKLIST[qid]:
            cells, snippets = [], []
            for t in ("R38-B", "R39"):
                hits = []
                for d in db[t]:
                    for nd in needles:
                        if nd.lower() in d["body"].lower():
                            hits.append((d["rank"], nd, d["body_chars"], snip(d["body"], nd)))
                            break
                if hits:
                    cells.append("是：" + ",".join(f"Doc {h[0]}" for h in hits[:4]))
                    snippets.append(f"`{t}` Doc {hits[0][0]} ({hits[0][2]}c): {hits[0][3]}")
                else:
                    cells.append("否")
            C.append(f"| {eid} | {desc} | {cells[0]} | {cells[1]} | {' '.join(snippets[:2]) or '—'} |")
        C.append("")
        C.append("### 历史答案（盲核对象）")
        for t in ("R38-B", "R39"):
            C.append(f"- **{t}** F={rb[t]['metrics']['factuality']} / CR={rb[t]['metrics']['context_recall']} / G={rb[t]['metrics']['groundedness']}")
            C.append(f"  - 答案：{rb[t]['answer']}")
            C.append(f"  - 评委理由：F={rb[t]['metrics']['factuality_reason']} | CR={rb[t]['metrics']['context_recall_reason']} | G={rb[t]['metrics']['groundedness_reason']}")
        C.append("")

    (OUT / "badcase_input_diff.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    (OUT / "evidence_checklist.md").write_text("\n".join(C) + "\n", encoding="utf-8")
    print("wrote", OUT / "badcase_input_diff.md")
    print("wrote", OUT / "evidence_checklist.md")


if __name__ == "__main__":
    main()
