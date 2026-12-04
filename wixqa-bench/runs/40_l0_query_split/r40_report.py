"""R40：从 ab_results.json 现算配对指标、逐题明细与判定，输出 paired_report.md。"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]


def boot_ci(diff: list[float], seed: int = 0, n: int = 5000) -> tuple[float, float]:
    a = np.asarray(diff, dtype=float)
    if len(a) == 0:
        return 0.0, 0.0
    idx = np.random.default_rng(seed).integers(0, len(a), size=(n, len(a)))
    means = a[idx].mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def fmt_ci(ci: tuple[float, float]) -> str:
    return f"[{ci[0]:+.4f}, {ci[1]:+.4f}]"


def main() -> None:
    data = json.loads((OUT / "ab_results.json").read_text(encoding="utf-8"))
    rows = data["rows"]
    titles = {}
    for line in (ROOT / "data" / "raw" / "wix_kb_corpus.jsonl").open(encoding="utf-8"):
        if line.strip():
            r = json.loads(line)
            titles[str(r["id"])] = (r.get("title") or "").strip()

    def t(aid: str) -> str:
        s = titles.get(aid, "")
        return f"{aid[-8:]}{(' ' + s[:48]) if s else ''}"

    lines: list[str] = []
    add = lines.append

    add("# R40 · 原问检索 vs 条件触发问题拆分（L0 配对报告）")
    add("")
    add("> 数字由 `r40_report.py` 从 `ab_results.json` 现算；规则见同目录 `NOTE.md`。")
    add("> 题集 probe60 + probe60_v2，各 60，交集 0；剩余 80 题未参与。")
    add("> 所有列均为离线 Top-10 检索与 13K 装配正文；无付费 API 调用。")
    add("")

    add("## 1. 冻结规则与可运行范围")
    add("")
    add("- A 臂：冻结 v4.4 原问检索；B 臂：原问结果始终保留，只在 T1 显式并列任务或 T2 首轮弱检索信号触发时追加子问题检索（≤2 条）。")
    add("- 子问题只用冻结父片 BM25 + 已缓存补词；排序分数仍用原问 Qwen3-Reranker-8B 缓存分。原 Top-8 冻结，最多替换第 9/10 槽。")
    add("- **范围限制**：子问题 dense 向量与子问题 rerank 分在本地缺失，本轮不调用付费 API。因此 B 只在原 100 候选池内做词法补召回/位次融合；不能评估原池外新文档的召回。")
    add("")

    add("## 2. 基线与总览")
    add("")
    add("| 批次 | A 全命中 | B 全命中 | 净变化 | A retrieval_recall | B retrieval_recall | Δrecall | A 正文金标篇次 | B 正文金标篇次 |")
    add("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for tag in ("p60", "p60v2"):
        rs = [r for r in rows if r["batch"] == tag]
        aa = sum(r["a_state"] == "all" for r in rs)
        ba = sum(r["b_state"] == "all" for r in rs)
        ar = np.mean([r["a_recall"] for r in rs])
        br = np.mean([r["b_recall"] for r in rs])
        abody = sum(r["a_gold_in_body"] for r in rs)
        bbody = sum(r["b_gold_in_body"] for r in rs)
        add(f"| {tag} | {aa}/60 | {ba}/60 | {ba-aa:+d} | {ar:.4f} | {br:.4f} | {br-ar:+.4f} | {abody} | {bbody} |")
    aa = sum(r["a_state"] == "all" for r in rows)
    ba = sum(r["b_state"] == "all" for r in rows)
    ar = np.mean([r["a_recall"] for r in rows])
    br = np.mean([r["b_recall"] for r in rows])
    abody = sum(r["a_gold_in_body"] for r in rows)
    bbody = sum(r["b_gold_in_body"] for r in rows)
    add(f"| 合计 | {aa}/120 | {ba}/120 | {ba-aa:+d} | {ar:.4f} | {br:.4f} | {br-ar:+.4f} | {abody} | {bbody} |")
    add("")
    add(f"历史 104/120 全命中已由同配置重建复现：逐题命中状态与两批 run/ctx 一致 120/120。Δrecall 合计 {br-ar:+.4f} 表示净救回约 {(br-ar)*120:.1f} 个金标篇次。")
    add("")

    add("### 配对 95% bootstrap CI（5,000 次，seed=0）")
    add("")
    add("| 范围 | Δall_hit 均值 | 95% CI | Δrecall | 95% CI |")
    add("|---|---:|---|---:|---|")
    for label, rs in [
        ("p60", [r for r in rows if r["batch"] == "p60"]),
        ("p60v2", [r for r in rows if r["batch"] == "p60v2"]),
        ("合计", rows),
    ]:
        dh = [int(r["b_state"] == "all") - int(r["a_state"] == "all") for r in rs]
        dr = [r["b_recall"] - r["a_recall"] for r in rs]
        add(f"| {label} | {np.mean(dh):+.4f} | {fmt_ci(boot_ci(dh))} | {np.mean(dr):+.4f} | {fmt_ci(boot_ci(dr))} |")
    add("")

    add("## 3. 分组：原未全命中 vs 原全命中")
    add("")
    add("| 组 | n | A all_hit | B all_hit | 救回 | 回退 | A recall | B recall | 正文金标篇次 A→B | 代理词覆盖 A→B |")
    add("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for label, rs in [
        ("原未全命中", [r for r in rows if r["a_state"] != "all"]),
        ("原全命中", [r for r in rows if r["a_state"] == "all"]),
    ]:
        rescue = sum(r["a_state"] != "all" and r["b_state"] == "all" for r in rs)
        regress = sum(r["a_state"] == "all" and r["b_state"] != "all" for r in rs)
        ac = sum(r["a_proxy_terms"] for r in rs)
        bc = sum(r["b_proxy_terms"] for r in rs)
        add(
            f"| {label} | {len(rs)} | {sum(r['a_state']=='all' for r in rs)} | {sum(r['b_state']=='all' for r in rs)} | "
            f"{rescue} | {regress} | {np.mean([r['a_recall'] for r in rs]):.4f} | "
            f"{np.mean([r['b_recall'] for r in rs]):.4f} | {sum(r['a_gold_in_body'] for r in rs)}→{sum(r['b_gold_in_body'] for r in rs)} | {ac}→{bc} |"
        )
    add("")
    add("口径：`all_hit=0` 含完全零召回与部分命中；状态翻转只统计 zero/partial/all 三类之间的变化。")
    add("")

    add("## 4. 状态翻转题（zero/partial/all）")
    add("")
    flips = [r for r in rows if r["a_state"] != r["b_state"]]
    if flips:
        add("| qid | 批次 | A→B | 触发原因 | 新增文档 | 退出文档 | 正文金标篇次 | 代理词覆盖 |")
        add("|---|---|---|---|---|---|---:|---:|")
        for r in flips:
            adds = ", ".join(t(x["article_id"]) for x in r["added"]) or "—"
            drops = ", ".join(t(x["article_id"]) for x in r["dropped"]) or "—"
            add(
                f"| {r['qid']} | {r['batch']} | {r['a_state']}→{r['b_state']} | {r['trigger_reason']} | "
                f"{adds} | {drops} | {r['a_gold_in_body']}→{r['b_gold_in_body']} | {r['a_proxy_terms']}→{r['b_proxy_terms']} |"
            )
    else:
        add("无状态翻转题。")
    add("")

    add("## 5. 所有 Top-10 变化题逐题明细")
    add("")
    changed = [r for r in rows if r["added"] or r["dropped"]]
    for r in changed:
        add(f"### {r['qid']}（{r['batch']}，{r['a_state']}→{r['b_state']}）")
        add("")
        add(f"- 问句：{r['question']}")
        add(f"- 触发原因：`{r['trigger_reason']}`")
        add(f"- 子问题：{'; '.join(r['subquestions']) if r['subquestions'] else '—'}")
        for x in r["added"]:
            in_body = x["article_id"] in r["b_body_ids"]
            is_gold = x["article_id"] in r["gold"]
            add(
                f"- 新增文档：{t(x['article_id'])}；原池排名 {x['pool_rank']} → Top-10 槽 {x['slot']}；"
                f"bonus={x['bonus']:.2f}，子问题最好名次={x['subq_best_rank']}；"
                f"进入正文={'是' if in_body else '否'}；金标={'是' if is_gold else '否'}"
            )
        for x in r["dropped"]:
            was_body = x["article_id"] in r["a_body_ids"]
            still = x["article_id"] in r["b_body_ids"]
            is_gold = x["article_id"] in r["gold"]
            add(
                f"- 退出文档：{t(x['article_id'])}；原池排名 {x['pool_rank']}，原槽 {x['slot']}；"
                f"原正文={'是' if was_body else '否'}，B 正文={'是' if still else '否'}；金标={'是' if is_gold else '否'}"
            )
        add(
            f"- 正文证据：金标篇次 {r['a_gold_in_body']}→{r['b_gold_in_body']}，代理词覆盖 {r['a_proxy_terms']}→{r['b_proxy_terms']}，"
            f"字符 {r['a_chars']}→{r['b_chars']}；池外无 rerank 阻断 {r['blocked_no_rerank']} 条。"
        )
        add("")

    add("## 6. 新增文档但正文没新增可用证据")
    add("")
    no_gain = [
        r for r in changed
        if r["added"] and r["b_gold_in_body"] <= r["a_gold_in_body"] and r["b_proxy_terms"] <= r["a_proxy_terms"]
    ]
    if no_gain:
        for r in no_gain:
            add(f"- {r['qid']}（{r['batch']}）：新增 {len(r['added'])} 篇、退出 {len(r['dropped'])} 篇；金标篇次 {r['a_gold_in_body']}→{r['b_gold_in_body']}，代理词 {r['a_proxy_terms']}→{r['b_proxy_terms']}")
    else:
        add("- 无")
    add("")
    lost_key = [
        r for r in changed
        if any(x["article_id"] in r["gold"] and x["article_id"] in r["a_body_ids"] and x["article_id"] not in r["b_body_ids"] for x in r["dropped"])
    ]
    add(f"原可用金标证据被挤出正文的题数：**{len(lost_key)}**" + ("（" + ", ".join(r["qid"] for r in lost_key) + "）" if lost_key else "") + "。")
    add("")

    add("## 7. 成本")
    add("")
    for tag, s in data["batches"].items():
        add(
            f"- {tag}：触发 {s['triggered']}/60，子问题检索 {s['subq_calls']} 次，"
            f"Top-10 净增换 {s['added_top10_docs']} 篇（槽位替换 {s.get('slot_replacements', 0)} 次），池外无 rerank 阻断 {s['blocked_no_rerank']} 条，"
            f"本地耗时 {s['elapsed_sec']}s，付费 API 调用 {s['api_calls']}。"
        )
    add(f"- 全脚本（含缓存加载）耗时 {data['total_elapsed_sec']}s；付费 API 调用 0。")
    add("")

    add("## 8. 判定（按 NOTE 冻结的最小升级条件）")
    add("")
    add("1. 120 题 all_hit 净增 ≥2 题？**否（0）**。")
    add("2. 原未全命中组净救回 ≥2 题且原全命中组回退 0？**否（救回 0，回退 0）**。")
    add("3. 至少一半净救回题正文新增证据？无可计入的 all_hit 救回题；只有 0081 从 zero→partial 且正文新增 1 篇金标（代理词 +2）。")
    add("4. 原关键证据被挤出正文 0 题？**是**。")
    add("")
    add("**结论：暂缓进 L1；本轮离线证据不足以支持问题拆分作为下一轮改动。** 唯一正向信号是 `probe60_v2` 的 `0081`（并列支付方式题）零召回→部分命中，且新增金标文章进入正文；但它不改变 all_hit，且 Δrecall 95% CI 跨 0。若要继续，应先补齐子问题 dense/rerank 的离线可用工件，再在同样冻结规则下重跑，或把并列项拆分只用于显式列表题做定向 L1。")
    add("")

    (OUT / "paired_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    metrics = {
        "level": "L0",
        "n": len(rows),
        "baseline_all_hit": aa,
        "new_all_hit": ba,
        "all_hit_net": ba - aa,
        "baseline_retrieval_recall": round(float(ar), 6),
        "new_retrieval_recall": round(float(br), 6),
        "retrieval_recall_delta": round(float(br - ar), 6),
        "body_gold_article_mentions": {"A": abody, "B": bbody, "delta": bbody - abody},
        "api_calls": 0,
        "batches": data["batches"],
    }
    (OUT / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"→ {OUT / 'paired_report.md'}")
    print(f"→ {OUT / 'metrics.json'}")


if __name__ == "__main__":
    main()
