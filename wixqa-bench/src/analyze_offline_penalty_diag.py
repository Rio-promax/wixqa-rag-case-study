"""离线诊断 A：v4.7 / v4.8 / v4.9 组合候选的实际装配产物对照（不调用任何模型）。

只读三份 ctx 缓存 + probe60_v2 + ew 金标 + R38-B/R39 最终 jsonl，输出：
  runs/41_offline_penalty_diag/offline_compare.md    人读对照与 60 题差异扫描
  runs/41_offline_penalty_diag/offline_compare.json  机器可读明细
  runs/41_offline_penalty_diag/evidence_snippets.md  关键文本逐字片段
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
OUT = ROOT / "runs" / "41_offline_penalty_diag"

CTX = {
    "v4.7": ROOT / "data/cache/ctx_v4_7_compact_struct_p60v2.jsonl",
    "v4.8": ROOT / "data/cache/ctx_v4_8_anchor_struct_p60v2.jsonl",
    "v4.9cand": ROOT / "data/cache/ctx_v49_anchor_penalty003_p60v2.jsonl",
}
RUNS = {
    "R38-B": ROOT / "runs/38_p60v2_ab/armB_v4_7_struct_final.jsonl",
    "R39": ROOT / "runs/39_v4_8_anchor_struct_p60v2/v4_8_anchor_struct.jsonl",
}

SEP = "===========================\n"
DOC_HEAD = re.compile(r"^\[Doc\s+\d+\]\s*([^\n]*)\n")


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.open(encoding="utf-8") if x.strip()]


def strip_item(text: str, idx: int) -> tuple[str, str]:
    s = text
    title = ""
    if idx == 0 and SEP in s:
        s = s.split(SEP, 1)[1]
    m = DOC_HEAD.match(s)
    if m:
        title = m.group(1).strip()
        s = s[m.end():]
    tail = f"\n[/Doc {idx + 1}]"
    if s.endswith(tail):
        s = s[:-len(tail)]
    return title, s.strip()


def docs_of(row: dict) -> list[dict]:
    out = []
    for i, it in enumerate(row.get("items") or []):
        title, body = strip_item(it.get("text", ""), i)
        out.append({
            "rank": i + 1,
            "aid": it["article_id"],
            "title": title,
            "url": it.get("url", ""),
            "body": body,
            "body_chars": len(body),
            "context_chars": len(it.get("text", "")),
        })
    return out


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?:])\s+|\n+", text)
    return [re.sub(r"\s+", " ", p).strip() for p in parts if len(re.sub(r"\s+", "", p)) >= 30]


def snippet(text: str, needle: str, before: int = 140, after: int = 240) -> str:
    i = text.lower().find(needle.lower())
    if i < 0:
        return ""
    return re.sub(r"\s+", " ", text[max(0, i - before): i + len(needle) + after]).strip()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    caches = {k: {r["qid"]: r for r in load_jsonl(p)} for k, p in CTX.items()}
    qids = list(caches["v4.7"].keys())
    assert len(qids) == 60 and all(set(c) == set(qids) for c in caches.values())
    ew = {f"expertwritten-{i:04d}": r for i, r in enumerate(load_jsonl(ROOT / "data/raw/wixqa_expertwritten.jsonl"))}
    run_rows = {k: {r["qid"]: r for r in load_jsonl(p)} for k, p in RUNS.items()}

    detail: dict = {}
    for qid in qids:
        versions = {v: docs_of(caches[v][qid]) for v in CTX}
        rec: dict = {"qid": qid, "versions": {}, "scan": {}}
        for v, docs in versions.items():
            body_chars = sum(d["body_chars"] for d in docs)
            eff = sum(d["context_chars"] for d in docs) + max(0, len(docs) - 1)
            gold_ids = set(ew[qid]["article_ids"])
            rec["versions"][v] = {
                "order": [d["aid"][:8] for d in docs],
                "body_chars": body_chars,
                "effective_chars": eff,
                "gold_body_chars": sum(d["body_chars"] for d in docs if d["aid"] in gold_ids),
                "docs": docs,
            }
        # 逐版本差异：排序变动 / 文本丢失（同 article_id 内按 30+ 字符句子比对）
        for base, cand in (("v4.7", "v4.9cand"), ("v4.8", "v4.9cand"), ("v4.7", "v4.8")):
            bdocs = {d["aid"]: d for d in versions[base]}
            cdocs = {d["aid"]: d for d in versions[cand]}
            order_moves = []
            for d in versions[cand]:
                if d["aid"] in bdocs and bdocs[d["aid"]]["rank"] != d["rank"]:
                    order_moves.append((d["aid"][:8], bdocs[d["aid"]]["rank"], d["rank"]))
            lost = []
            gained = []
            for aid, bd in bdocs.items():
                cd = cdocs.get(aid)
                if not cd:
                    continue
                bs, cs = set(sentences(bd["body"])), set(sentences(cd["body"]))
                for s in bs - cs:
                    lost.append({"aid": aid[:8], "text": s})
                for s in cs - bs:
                    gained.append({"aid": aid[:8], "text": s})
            rec["scan"][f"{base}->{cand}"] = {
                "order_moves": order_moves,
                "lost_n": len(lost),
                "gained_n": len(gained),
                "lost": lost,
                "gained": gained,
            }
        detail[qid] = rec

    # ---------- 三道定向证据 ----------
    targets = {
        "expertwritten-0031": {
            "needles": ["Expires in", "Expired", "Final", "Accepted", "Lost", "Disputed", "Action needed", "Won"],
            "article_prefix": "a4bf9c1c",
        },
        "expertwritten-0023": {
            "needles": ["Customer Care", "7 business days", "Business Description", "Doing Business As"],
            "article_prefix": "49d9e88f",
        },
        "expertwritten-0180": {
            "needles": ["Read & Write", "Read and Write", "Write mode", "Mirror on Site", "A-Z"],
            "article_prefix": "",  # 金标 3e67c735 未进 Top-10，按语义替代材料核对
        },
    }
    target_report: dict = {}
    for qid, cfg in targets.items():
        per_v = {}
        for v, docs in ((k, docs_of(caches[k][qid])) for k in CTX):
            hits = {}
            for nd in cfg["needles"]:
                loc = []
                for d in docs:
                    if nd.lower() in d["body"].lower():
                        loc.append({
                            "rank": d["rank"], "aid": d["aid"][:8], "title": d["title"],
                            "body_chars": d["body_chars"],
                            "snippet": snippet(d["body"], nd),
                        })
                hits[nd] = loc
            anchor = None
            if cfg["article_prefix"]:
                for d in docs:
                    if d["aid"].startswith(cfg["article_prefix"]):
                        anchor = {"rank": d["rank"], "body_chars": d["body_chars"], "aid": d["aid"][:8]}
            per_v[v] = {"anchor": anchor, "needles": hits}
        target_report[qid] = per_v

    (OUT / "offline_compare.json").write_text(
        json.dumps({"detail": detail, "targets": target_report}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )

    # ---------- Markdown 人读报告 ----------
    L: list[str] = ["# 离线上下文对照：v4.7 / v4.8 / v4.9 组合候选", ""]
    L.append("- 数据源：三份实际构建的 ctx jsonl；`v4.9cand` = v4.8 锚点装配 + `OVERVIEW_PENALTY=0.03`。")
    L.append("- 本文件只回答「模型能看到什么」；不含任何新作答或评委结果。")
    L.append("- 候选构建日志：`build_ctx_v49.log`；脚本差异：`candidate_builder.diff`。")
    L.append("")
    L.append("## 0. 预算硬校验（从实际 items/text 现算）")
    L.append("")
    L.append("| 版本 | avg body | max body | avg effective | max effective | >20K body | >22K effective |")
    L.append("|---|---:|---:|---:|---:|---:|---:|")
    for v in CTX:
        bs = [detail[q]["versions"][v]["body_chars"] for q in qids]
        es = [detail[q]["versions"][v]["effective_chars"] for q in qids]
        L.append(f"| {v} | {sum(bs)/60:,.1f} | {max(bs):,} | {sum(es)/60:,.1f} | {max(es):,} | "
                 f"{sum(b > 20000 for b in bs)} | {sum(e > 22000 for e in es)} |")
    L.append("")
    L.append("## 1. 三道定向题")
    L.append("")
    for qid, cfg in targets.items():
        L.append(f"### {qid} — {ew[qid]['question'][:100]}")
        L.append("")
        L.append("| 版本 | 锚点文档排名/字符 | " + " | ".join(cfg["needles"]) + " |")
        L.append("|---|---|" + "---|" * len(cfg["needles"]))
        for v in CTX:
            t = target_report[qid][v]
            a = t["anchor"]
            ac = f"rank {a['rank']} / {a['body_chars']}c" if a else "（金标未进 Top-10）"
            cells = []
            for nd in cfg["needles"]:
                locs = t["needles"][nd]
                cells.append("✓" + ",".join(str(x["rank"]) for x in locs) if locs else "—")
            L.append(f"| {v} | {ac} | " + " | ".join(cells) + " |")
        L.append("")
        for v in CTX:
            for nd in cfg["needles"]:
                for loc in target_report[qid][v]["needles"][nd]:
                    L.append(f"- `{v}` / `{nd}` / Doc {loc['rank']} ({loc['aid']}, {loc['body_chars']}c): {loc['snippet']}")
        L.append("")
    L.append("## 2. 60 题差异扫描（v4.9 相对两版）")
    L.append("")
    L.append("> 标注口径：`保留` = 金标正文未缩短且无 30 字以上关键句丢失；`恢复` = 候选金标正文长于 v4.8；"
             "`回退` = 金标正文缩短 >200 字或相对 v4.8 丢失 ≥1 句 30 字以上文本；其余记 `平`。" )
    L.append("")
    L.append("| qid | 排序变动(v8→cand) | 金标正文 v7/v8/cand | 丢失句(v8→cand) | 判定 |")
    L.append("|---|---|---:|---:|---|")
    labels: dict[str, str] = {}
    for qid in qids:
        v7, v8, v9 = (detail[qid]["versions"][x] for x in ("v4.7", "v4.8", "v4.9cand"))
        scan = detail[qid]["scan"]["v4.8->v4.9cand"]
        moves = len(scan["order_moves"])
        lost = scan["lost_n"]
        g7, g8, g9 = v7["gold_body_chars"], v8["gold_body_chars"], v9["gold_body_chars"]
        if g9 > g8 + 200:
            lab = "恢复"
        elif g9 < g8 - 200 or lost >= 1:
            lab = "回退"
        elif g7 == g8 == g9 and moves == 0:
            lab = "平"
        else:
            lab = "保留"
        labels[qid] = lab
        L.append(f"| {qid[-4:]} | {moves} | {g7}/{g8}/{g9} | {lost} | {lab} |")
    L.append("")
    L.append("### 回退候选的人工核对清单（丢失句逐字）")
    L.append("")
    for qid in qids:
        if labels[qid] != "回退":
            continue
        scan = detail[qid]["scan"]["v4.8->v4.9cand"]
        if not scan["lost"]:
            continue
        L.append(f"**{qid}**（金标正文 {detail[qid]['versions']['v4.8']['gold_body_chars']} → "
                 f"{detail[qid]['versions']['v4.9cand']['gold_body_chars']}）")
        for x in scan["lost"][:4]:
            L.append(f"- Doc {x['aid']}: {x['text'][:260]}")
        L.append("")
    L.append("### 恢复/保留中相对 v4.7 仍有丢失句的题")
    L.append("")
    for qid in qids:
        if labels[qid] in ("回退", "平"):
            continue
        scan = detail[qid]["scan"]["v4.7->v4.9cand"]
        if scan["lost"]:
            L.append(f"**{qid}**: " + " / ".join(f"Doc {x['aid']}: {x['text'][:180]}" for x in scan["lost"][:3]))
    (OUT / "offline_compare.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    # ---------- 逐字片段文件 ----------
    S: list[str] = ["# 关键证据逐字片段（v4.7 / v4.8 / v4.9 候选）", ""]
    for qid, cfg in targets.items():
        S.append(f"## {qid}")
        S.append(f"Q: {ew[qid]['question']}")
        S.append(f"GOLD: {ew[qid]['answer'][:900]}")
        S.append("")
        for v in CTX:
            S.append(f"### {v}")
            for nd in cfg["needles"]:
                for loc in target_report[qid][v]["needles"][nd]:
                    S.append(f"- `{nd}` @ Doc {loc['rank']} / {loc['aid']} / body={loc['body_chars']}:\n  {loc['snippet']}")
            S.append("")
    (OUT / "evidence_snippets.md").write_text("\n".join(S) + "\n", encoding="utf-8")

    print(f"wrote {OUT/'offline_compare.md'}")
    print("labels: " + str({lab: sum(1 for q in qids if labels[q] == lab)
                            for lab in ("保留", "恢复", "回退", "平")}))
    for lab in ("恢复", "回退"):
        print(lab, [q[-4:] for q in qids if labels[q] == lab])


if __name__ == "__main__":
    main()
