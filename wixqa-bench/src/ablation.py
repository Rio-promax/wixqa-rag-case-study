"""扫描 runs/**/*.jsonl，生成消融对照矩阵。

框架（LangGraph / LangChain）本身不提供实验管理；消融是这一层自己做的：
  run_agent13.py 的 CLI 参数  = 自变量
  每题一条 jsonl              = 原始观测
  report.py / ablation.py     = 聚合与对照

用法：
    python src/ablation.py                      # 打印矩阵到终端
    python src/ablation.py --out index/ablation_matrix.md
"""
from __future__ import annotations

import argparse
import json
import statistics as st
from pathlib import Path

import config as C


def _mean(vals):
    v = [x for x in vals if x is not None]
    return sum(v) / len(v) if v else None


def _fmt(x, nd=3):
    return "—" if x is None else f"{x:.{nd}f}"


def load_run(path: Path) -> dict | None:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    if not rows:
        return None
    r0 = rows[0]
    cfg = r0.get("config", {})
    m = [r.get("metrics", {}) for r in rows]
    qids = [r["qid"] for r in rows]
    return {
        "file": path.name,
        # 两个 run 可能同名（22/24 都是 ab_v3_A_p60.jsonl），必须带目录才能区分
        "rel": path.relative_to(C.RUNS_DIR).as_posix() if path.is_relative_to(C.RUNS_DIR) else path.name,
        "ctx": cfg.get("ctx_file") or "—",
        "n": len(rows),
        "qid_0": qids[0].split("-")[-1],
        "qid_1": qids[-1].split("-")[-1],
        "model": r0.get("model", "?"),
        "k": cfg.get("k", "?"),
        "chunk": cfg.get("chunk_mode", "article(旧记录)"),
        "doc": cfg.get("doc_chars", "?"),
        "kb": cfg.get("kb_limit") or "full",
        "judge": r0.get("judge_model") or "none",
        "samples": r0.get("judge_samples", "?"),
        # 评审不全的 run（如中途欠费 402）不能把"28 题的均值"当 60 题结果展示
        "scored": sum(1 for x in m if x.get("factuality") is not None),
        "fact": _mean([x.get("factuality") for x in m]),
        "crec": _mean([x.get("context_recall") for x in m]),
        "gnd": _mean([x.get("groundedness") for x in m]),
        "f1": _mean([x.get("f1") for x in m]),
        "hit": _mean([x.get("retrieval_hit") for x in m]),
        "chars": _mean([r.get("prompt_chars") for r in rows]),
        "tok": _mean([(u.get("prompt_tokens") if isinstance((u := r.get("usage")), dict) else None) for r in rows]),
        "lat": _mean([(v.get("total") if isinstance((v := r.get("latency_ms")), dict) else None) for r in rows]),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="", help="可选：把矩阵写成 markdown 文件")
    args = ap.parse_args()

    runs = [load_run(p) for p in sorted(C.RUNS_DIR.rglob("*.jsonl"))]
    runs = [r for r in runs if r]
    runs.sort(key=lambda r: (r["n"], r["file"]))

    head = (
        "| 文件 | n | 题号 | 作答模型 | chunk | 每篇字符 | k | KB | judge | "
        "Fact | CR | Gnd | F1 | 命中 | 上下文字符 | prompt tok | 延迟 ms |"
    )
    lines = [
        "# 消融对照矩阵",
        "",
        "由 `python src/ablation.py` 自动生成。同一行 = 一次独立运行；"
        "**只有「题号 + judge + 其余配置相同、仅一个自变量不同」的两行才构成受控对照**。",
        "",
        head,
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in runs:
        full = r["scored"] == r["n"]
        judge_cell = f"{r['judge']}×{r['samples']}" if full else f"{r['judge']}×{r['samples']} ⚠{r['scored']}/{r['n']}"
        lines.append(
            f"| `{r['rel']}` | {r['n']} | {r['qid_0']}–{r['qid_1']} | {r['model']} | "
            f"{r['chunk']} | {r['doc']} | {r['k']} | {r['kb']} | {judge_cell} | "
            f"{_fmt(r['fact'] if full else None)} | {_fmt(r['crec'] if full else None)} | "
            f"{_fmt(r['gnd'] if full else None)} | {_fmt(r['f1'])} | "
            f"{_fmt(r['hit'])} | {_fmt(r['chars'], 0)} | {_fmt(r['tok'], 0)} | {_fmt(r['lat'], 0)} |"
        )

    # 自动找出受控对照：题目集合 + judge + 模型相同，且其余配置有差异
    groups: dict[tuple, list[dict]] = {}
    for r in runs:
        # model 不进 key：它本身就是一条合法的自变量（换模型对照）
        key = (r["qid_0"], r["qid_1"], r["n"], r["judge"], r["samples"], r["kb"])
        groups.setdefault(key, []).append(r)
    # judge=none 的是链路冒烟（只有 cheap 指标），kb 受限的是小规模验证，评审不全的也不能算，都不进受控对照
    pairs = [
        (k, v) for k, v in groups.items()
        if len(v) > 1 and k[3] != "none" and k[5] == "full"
        and all(g["scored"] == g["n"] for g in v)
    ]

    lines += ["", "## 自动识别的受控对照", ""]
    if not pairs:
        lines.append("（当前没有两行满足全部控制变量相同）")
    for key, group in pairs:
        axes = {}
        for field in ("model", "chunk", "doc", "k", "kb", "judge", "ctx"):
            vals = {str(g[field]) for g in group}
            if len(vals) > 1:
                axes[field] = sorted(vals)
        lines.append(
            f"- **题 {key[0]}–{key[1]}（n={key[2]}）**，judge={key[3]}×{key[4]}，"
            f"KB={key[5]}：变化轴 {axes or '无（config 里没有可区分的字段，差异见各自 NOTE）'}，文件 "
            + ", ".join(f"`{g['rel']}`" for g in group)
        )
        for g in group:
            lines.append(
                f"  - `{g['rel']}`：Fact {_fmt(g['fact'])}，"
                f"上下文 {_fmt(g['chars'], 0)} 字符 / {_fmt(g['tok'], 0)} token，"
                f"检索命中 {_fmt(g['hit'])}"
            )

    lines += [
        "",
        "## 说明",
        "",
        "- `chunk=original` 行若 `KB≠full`，是**有限语料的链路验证**，不能与全量行比较绝对分数。",
        "- 早期记录没有 `chunk_mode` 字段，一律按 `article` 处理。",
        "- `judge` 列带 `⚠k/n` 的是**评审不全**的 run（中途欠费/报错），F/CR/G 显示为 `—`；"
        "它的命中与字符仍有效，但不得参与分数对照。",
        "- 离线检索消融（BM25 / dense / RRF × k=3/5/10/15）不产生 jsonl，"
        "矩阵在 `data/cache/retr_scores.npz`，用 `np.load` 读。",
        "- **LangGraph/LangChain 不提供这张表**；它来自 CLI 自变量 + 逐题 jsonl + 本脚本聚合。",
        "",
    ]
    text = "\n".join(lines)
    print(text)
    if args.out:
        p = Path(args.out)
        p = p if p.is_absolute() else C.RUNS_DIR / p
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        print(f"\n-> {p}")


if __name__ == "__main__":
    main()
