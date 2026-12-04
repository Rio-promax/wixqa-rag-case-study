# AGENTS.md — 本目录只有一件事

`wixqa-bench/` 是唯一项目：用 WixQA 200 题评测开源客服 Agent，做检索 / 切分 / rerank 的成本–精度实验。

## 开始前

**完整读取 `wixqa-bench/AGENTS.md`**（12 KB，8 节：硬约束、目录地图、数据契约、命令、实验归档清单、指标红线、已知坑、验证清单）。不要只依据本页摘要行事。

## 三条容易踩的

1. 被测对象 `wixqa-bench/agent/agent13/agent.py` 是仓库原文快照，禁止修改；所有改动在 `src/run_agent13.py` 运行时注入。
2. `wixqa-bench/data/raw/` 是 2024-12-02 的 KB 快照，不要替换，否则金标 `article_id` 全对不上。
3. 本目录**没有 `tests/`**。验证入口是 `wixqa-bench/AGENTS.md` 第 8 节，实验记录在 `wixqa-bench/runs/`（只增不改）。

## 密钥

`.env` 在工作区根（本目录）。`wixqa-bench/src/embed_bge_m3.py` 按 `parent.parent.parent / ".env"` 读取 `SILICONFLOW_API_KEY`，**不要移动这个文件**，否则向量化脚本直接报「未找到 key」。
