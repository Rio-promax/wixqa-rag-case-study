# 47 · 全 200 题终版上下文 × `qwen3.7-flash` 作答 × `qwen3.8-flash` 异构评委

- **日期**：2026-12-03
- **等级**：L2（200 题全量确认，按用户指令执行；不改变 R46 封板配置，仅换作答模型为 `qwen3.7-flash` 并做全量同尺子对齐）
- **状态**：已完成并归档；结果数字已与 `paired_report.md` / `metrics.json` 现算对齐（数字以 jsonl 为准）
- **硬约束核对**：`agent/agent13/agent.py` sha256-16 `7a850e161b98dfc8` 未改；`data/raw/*` 四文件哈希未改；既有 `runs/**/*.jsonl` 未覆盖；全部新产物落在 `runs/47_v4_7_qwen37_full200/` 与新缓存文件

## 1. 题集与跑前断言

- 题集：`data/raw/wixqa_expertwritten.jsonl` 全量 200 题。raw 文件无 `qid` 字段，按行序生成 `expertwritten-0000` ~ `expertwritten-0199`；用户消息中的 `0001`~`0200` 为笔误，按 raw 实际编号对齐。
- 三片题集：`runs/index/probe60.jsonl`(60) + `probe60_v2.jsonl`(60) + `holdout80.jsonl`(80) = 200，交集为 0、无重复、全部在 06-R0。
- 统一上下文缓存：`data/cache/ctx_v4_7_compact_struct_full200.jsonl`（新文件，200 题按 raw 顺序）。来源：
  - `ctx_v4_7_compact_struct_p60_final.jsonl`：新补建，按 R38 Arm B / R46 终版 **Top-1~3** 规则（旧 `ctx_v4_7_compact_struct_p60.jsonl` 为 Top-1~2 早期版，本轮未用）；
  - `ctx_v4_7_compact_struct_p60v2.jsonl`、`ctx_v4_7_compact_struct_holdout80.jsonl`：复用终版缓存。
- 断言（`preflight.json`）：200/200 唯一对齐；max body **20,000 ≤ 20,000**；max effective **21,473 ≤ 22,000**；超限 0；三片 max 分别为 21,383 / 21,473 / 21,371；冻结文件 sha256-16 留档。

## 2. 冻结配置（不调参）

| 项 | 值 |
|---|---|
| 上下文 | `v4.7_compact_struct`（20K 正文 / 22K effective；目录 + `[Doc i]` 边界在正文预算外） |
| Prompt | `--prompt-mode deep_v2_struct` |
| 作答 | `qwen3.7-flash` @ 百炼，`--max-tokens 1500 --thinking off --escalation bypass`，`--ctx-file` 跳过在线检索 |
| 评委 | `qwen3.8-flash`，**F×3 / G×1 / CR×1（实测，未 skip CR）** |
| 统计 | 全部从 jsonl 现算；配对 bootstrap 5,000 次 / seed 0 / 90% 与 95% percentile CI；判定以 90% CI 为准 |

## 3. 执行过程

- 冒烟 2 题：`expertwritten-0000` / `expertwritten-0191`；问答 2/2、评委 2/2，err / 空答 / 缺评 / `judge_error` / trunc 全 0，max effective 21,106；冒烟 F 0.9917 / CR 1.0000 / G 0.9750。通过后开全量。
- 全量作答 200/200：1 题 `expertwritten-0020` 遇 `APIConnectionError` 空答，**原 jsonl 未覆盖**，同参只补跑这 1 题到 `answers_retry_1.jsonl`（成功），由 `src/r47_merge_answers.py` 合并为 `answers_final.jsonl`；err/空答/trunc 全 0。
- 评委 200/200：从 final 答案只重评，F×3/G×1/CR×1；judge token in/out **2,616,247 / 51,223**。
- 延迟异常：`expertwritten-0168` 的 total 延迟含本机约 12.6 小时系统挂起（45,480,131 ms），原始均值 242,582.6 ms；剔除该异常后 15,258.3 ms。jsonl 原始观测未改动。
- 终检 `final_qc.json`：err 0、空答 0、缺评 0、`judge_error` 0、trunc 0、max effective 21,473。

## 4. 结果（从 `metrics.json` / `paired_report.md` 现算，5,000 次配对 bootstrap / seed 0）

**全量 200 题主指标（90% / 95% CI）**：F **0.9145** [0.8927,0.9350] / [0.8878,0.9383]；CR **0.9337** [0.9087,0.9565] / [0.9027,0.9602]；G **0.9152** [0.9002,0.9302] / [0.8972,0.9327]；all_hit **0.8600**（172/200）；retrieval_recall **0.8967**；avg tokens **5,049.6**；avg latency 原始 242,582.6 ms（剔除挂起 15,258.3 ms）。

**同模型同评委配对（R47 − 06-R0，200 题逐题配对）**：

| 指标 | 全 200 | 06-R0 | Δ | 90% CI | 95% CI | 涨/跌/平 | 判定 |
|---|---:|---:|---:|---|---|---|---|
| F | 0.9145 | 0.7937 | **+0.1207** | [+0.0891,+0.1520] | [+0.0822,+0.1595] | 108/23/69 | **通过** |
| CR | 0.9337 | 0.8668 | **+0.0670** | [+0.0315,+0.1025] | [+0.0260,+0.1100] | 37/16/147 | **通过** |
| G | 0.9152 | 0.9087 | +0.0065 | [−0.0136,+0.0273] | [−0.0172,+0.0310] | 50/83/67 | 无差异（CI 跨 0） |
| all_hit | 0.8600 | 0.6850 | **+0.1750** | [+0.1200,+0.2300] | [+0.1100,+0.2400] | 43/8/149 | **通过** |
| retrieval_recall | 0.8967 | 0.7567 | **+0.1400** | [+0.0916,+0.1867] | [+0.0825,+0.1967] | 46/10/144 | **通过** |

**三片明细**：probe60 (n=60) F **0.9036** / CR 0.9083 / G 0.9183 / all_hit 0.8667 / recall 0.9028；probe60_v2 (n=60) F **0.9339** / CR 0.9392 / G 0.9100 / all_hit 0.8667 / recall 0.8917；holdout80 (n=80) F **0.9081** / CR 0.9488 / G 0.9169 / all_hit 0.8500 / recall 0.8958。分片 vs R0 配对 F 分别为 **+0.1769 [+0.1133,+0.2467]**、**+0.1200 [+0.0736,+0.1711]**、**+0.0792 [+0.0296,+0.1298]**，三片均不跨 0 → 方向一致。

## 5. 决定

- **F 与 CR 均通过**（90% CI 不跨 0），检索层 all_hit 与 retrieval_recall 也显著优于 06-R0；G 无差异（且 R0 为 G×3、本轮 G×1，G 配对仅作参考）。
- 三片 F 配对全部不跨 0；holdout80 的 G Δ−0.0310 CI 不跨 0 → 该片 G 记为**失败（下降）**，但全量 G 无差异，不据此改配置。
- 本轮含 ctx + Prompt + 作答模型多变量（相对 06-R0），不可拆分归因；作答/评委不同族，已避开同族自评风险。
- 结果**不推翻 R46 封板**：R46 冻结的是 `gpt-6.1-sol` 作答 + qwen3.8 主验收口径；本轮是按用户指令新增的 `qwen3.7-flash` 作答全量确认，给出同尺子下 200 题的新对照点。

## 6. 产物

- 脚本（仅新增 `src/`）：`build_ctx_v4_7_compact_struct_p60_final.py`、`r47_preflight.py`、`r47_merge_answers.py`、`r47_qc.py`、`r47_report.py`。
- 缓存：`data/cache/ctx_v4_7_compact_struct_p60_final.jsonl`、`ctx_v4_7_compact_struct_full200.jsonl`。
- 本目录：`NOTE.md`、`preflight.json`、`preflight.log`、`ctx_build_p60.log`、`qids_smoke2.txt`、`smoke2_answers.jsonl`、`smoke2_qwen38.jsonl`、`smoke2_answer.log`、`smoke2_judge.log`、`smoke2_qc.json`、`answers_full200.jsonl`、`run_answers.log`、`qids_retry_1.txt`、`answers_retry_1.jsonl`、`run_retry_1.log`、`merge.log`、`answers_final.jsonl`、`scores_qwen38.jsonl`、`run_judge.log`、`final_qc.json`、`final_qc.log`、`paired_report.md`、`metrics.json`、`report.log`。
