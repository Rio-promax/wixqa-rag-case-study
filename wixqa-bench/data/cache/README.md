# `data/cache/` 说明

本目录在本地运行时保存了约 **8.3 GB** 的稠密向量矩阵（`.f32` / `.npz`）、BM25 倒排索引（`.pkl`）以及全量切分中间产物（`chunks_*.jsonl` / `v4_slices.jsonl`）。因超出 GitHub 单文件与仓库体量限制，这些**可由 `src/` 脚本完整重建的大体积索引文件**已通过 `.gitignore` 排除。

## 本仓库直接随附的轻量可复用资产

为了便于直接复现端到端生成、重评与统计分析（无需重新跑向量化与离线标注），本目录保留了以下轻量产物：

- **离线先验与补词**：`doctype_deepseek.jsonl`（6,221 篇文档体裁标注）、`exp_terms_deepseek_v41.jsonl` / `exp_terms_qwen35_9b.jsonl`
- **精排与指标缓存**：`rerank_v4_*.jsonl`、`v4*_metrics_*.json`
- **终版冻结上下文（可直接传给 `run_agent13.py --ctx-file`）**：
  - `ctx_v4_7_compact_struct_p60_final.jsonl`（probe60 终版 Top-3 规则）
  - `ctx_v4_7_compact_struct_p60v2.jsonl`（R38 Arm B）
  - `ctx_v4_7_compact_struct_holdout80.jsonl`（R46 封板盲测 80 题）
  - `ctx_v4_7_compact_struct_full200.jsonl`（R47 全量 200 题统一上下文）
  - `ctx_v4_4_{p60,p60v2,holdout80}.jsonl`（v4.4 对照基线上下文）

## 如需从零重建全量离线索引

在 `wixqa-bench/` 目录下依次运行：

```bash
python src/chunk_struct_v3.py        # 生成 L0 细粒度结构块 (50,084 块)
python src/bm25_index.py             # 生成整篇标识符切分 BM25 索引
python src/build_v4_ctx.py --help    # 生成规范父片 (27,773 片)、bge-m3 向量、5 路 RRF 与 Rerank
```
