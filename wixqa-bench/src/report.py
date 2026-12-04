"""汇总 jsonl 结果，输出 markdown 报告。

用法：python report.py --path out/expertwritten_bm25.jsonl
"""
from __future__ import annotations

import argparse
import json
import statistics as st
from pathlib import Path

import config as C
import metrics


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def _pct(xs, p):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    k = max(0, min(len(xs) - 1, int(round((p / 100) * (len(xs) - 1)))))
    return xs[k]


def _fmt(x, nd=3):
    return "-" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def _ci95(xs):
    xs = [x for x in xs if x is not None]
    if len(xs) < 2:
        return None
    sd = st.stdev(xs)
    return 1.96 * sd / (len(xs) ** 0.5)


def summarize(recs: list[dict]) -> dict:
    m = [r.get("metrics", {}) for r in recs]
    lat = [r["latency_ms"].get("total") for r in recs]
    gen = [r["latency_ms"].get("generate") for r in recs if r["latency_ms"].get("generate") is not None]
    ret = [r["latency_ms"].get("retrieve") for r in recs if r["latency_ms"].get("retrieve") is not None]
    toks = [r["usage"].get("total_tokens") for r in recs]
    gold_n = [len(r.get("gold_article_ids", [])) for r in recs]
    preds = [r["answer"] for r in recs]
    golds = [r["gold_answer"] for r in recs]
    return {
        "n": len(recs),
        "factuality": _mean([x.get("factuality") for x in m]),
        "factuality_ci": _ci95([x.get("factuality") for x in m]),
        "context_recall": _mean([x.get("context_recall") for x in m]),
        "groundedness": _mean([x.get("groundedness") for x in m]),
        "f1": _mean([x.get("f1") for x in m]),
        "rouge1": _mean([x.get("rouge1") for x in m]),
        "rouge2": _mean([x.get("rouge2") for x in m]),
        "bleu4_item_mean": _mean([x.get("bleu4") for x in m]),
        "bleu4_corpus": metrics.bleu_corpus(preds, golds),
        "retrieval_hit": _mean([x.get("retrieval_hit") for x in m]),
        "retrieval_recall": _mean([x.get("retrieval_recall") for x in m]),
        "lat_p50": _pct(lat, 50),
        "lat_p95": _pct(lat, 95),
        "lat_mean": _mean(lat),
        "gen_p50": _pct(gen, 50),
        "ret_p50": _pct(ret, 50),
        "tok_mean": _mean(toks),
        "tok_total": sum(t for t in toks if t),
        "escalation_rate": _mean([1.0 if r.get("escalated") else 0.0 for r in recs]),
        "esc_trigger_rate": _mean(
            [1.0 if (r.get("would_escalate") or r.get("escalation_triggered")) else 0.0 for r in recs]
        ),
        "errors": sum(1 for r in recs if r.get("error")),
        "truncated": sum(1 for r in recs if r.get("truncated")),
        "multi_doc_rate": _mean([1.0 if n > 1 else 0.0 for n in gold_n]),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    path = Path(args.path)
    recs = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not recs:
        raise SystemExit("文件为空")

    overall = summarize(recs)
    single = summarize([r for r in recs if len(r.get("gold_article_ids", [])) <= 1])
    multi = summarize([r for r in recs if len(r.get("gold_article_ids", [])) > 1])

    rows = [
        ("样本数 n", "n", 0),
        ("Factuality (LLM judge)", "factuality", 3),
        ("  ±95% CI", "factuality_ci", 3),
        ("Context Recall (LLM judge)", "context_recall", 3),
        ("Groundedness (补充, 非论文口径)", "groundedness", 3),
        ("检索全命中率 (all gold in top-k)", "retrieval_hit", 3),
        ("检索召回率 (article level)", "retrieval_recall", 3),
        ("F1 (token)", "f1", 3),
        ("ROUGE-1 (F 值，n=1 时与 F1 相同)", "rouge1", 3),
        ("ROUGE-2", "rouge2", 3),
        ("BLEU-4 (句级均值)", "bleu4_item_mean", 3),
        ("BLEU-4 (语料级)", "bleu4_corpus", 3),
        ("延迟 p50 (ms)", "lat_p50", 0),
        ("延迟 p95 (ms)", "lat_p95", 0),
        ("延迟均值 (ms)", "lat_mean", 0),
        ("  检索 p50 (ms)", "ret_p50", 0),
        ("  生成 p50 (ms)", "gen_p50", 0),
        ("token 均值/题", "tok_mean", 0),
        ("token 总量", "tok_total", 0),
        ("实际转人工率", "escalation_rate", 3),
        ("原文升级关键词会命中率", "esc_trigger_rate", 3),
        ("报错数", "errors", 0),
        ("被 max_tokens 截断数", "truncated", 0),
    ]

    lines = [
        f"# WixQA 评测报告 — {path.stem}",
        "",
        f"- 数据：`{path}`",
        f"- 多文档题占比：{_fmt(overall['multi_doc_rate'])}（金标 article_ids > 1）",
    ]
    cfg = recs[0].get("config") or {}
    if cfg:
        lines.append(
            f"- 配置：k={cfg.get('k')}，单篇上限 {cfg.get('doc_chars')} 字符，"
            f"{cfg.get('retriever')}，产品名补丁 {cfg.get('product_patch')}"
        )
    lines.append(f"- 被测模型：{recs[0].get('model')}；评审模型：{recs[0].get('judge_model')}"
                 f"（Factuality/Groundedness 各评 {recs[0].get('judge_samples')} 次取均值）")
    lines += [
        "",
        "| 指标 | 全量 | 单文档题 | 多文档题 |",
        "|---|---|---|---|",
    ]
    for label, key, nd in rows:
        lines.append(
            f"| {label} | {_fmt(overall[key], nd)} | {_fmt(single[key], nd)} | {_fmt(multi[key], nd)} |"
        )

    lines += ["", "## 分层含义", "",
              "- **单文档题 vs 多文档题**的差距，衡量这个 agent 的多跳能力。"
              "agent 13 是线性 retrieve→generate，只有一次检索机会，多文档题是它的结构性短板。",
              "- **Context Recall 高但 Factuality 低** → 检索到了，生成没用上（改 prompt 或换模型）。",
              "- **Context Recall 低** → 检索没找到（改 chunk、k、换 dense）。", ""]

    # 检索命中 × 生成质量 交叉表
    hit_yes = [r for r in recs if r.get("metrics", {}).get("retrieval_hit") == 1.0]
    hit_no = [r for r in recs if r.get("metrics", {}).get("retrieval_hit") == 0.0]
    if hit_yes or hit_no:
        lines += [
            "## 检索命中 vs 生成质量",
            "",
            "| 分组 | n | Factuality | Context Recall | Groundedness |",
            "|---|---|---|---|---|",
        ]
        for label, grp in (("金标文章全部进 top-k", hit_yes), ("金标文章未全进 top-k", hit_no)):
            if not grp:
                continue
            g = summarize(grp)
            lines.append(
                f"| {label} | {g['n']} | {_fmt(g['factuality'])} | "
                f"{_fmt(g['context_recall'])} | {_fmt(g['groundedness'])} |"
            )
        lines += ["", "两组差值就是「检索没找到」对最终答案的实际杀伤力。", ""]

    # 低分样例
    bad = sorted(
        [r for r in recs if (r.get("metrics", {}).get("factuality") is not None)],
        key=lambda r: r["metrics"]["factuality"],
    )[:5]
    if bad:
        lines += ["## Factuality 最低的 5 题", ""]
        for r in bad:
            mm = r["metrics"]
            lines += [
                f"### {r['qid']} — factuality={mm['factuality']:.2f}, "
                f"recall={_fmt(mm['context_recall'])}, grounded={_fmt(mm.get('groundedness'))}",
                f"- Q: {r['question']}",
                f"- 生成: {(r['answer'] or '')[:300]}",
                f"- 金标: {(r['gold_answer'] or '')[:300]}",
                f"- judge: {mm.get('factuality_reason', '')}",
                "",
            ]

    report = "\n".join(lines)
    out = Path(args.out) if args.out else path.parent / f"{path.stem}_report.md"
    out.write_text(report, encoding="utf-8")
    print(report)
    print(f"\n已保存 → {out}")


if __name__ == "__main__":
    main()
