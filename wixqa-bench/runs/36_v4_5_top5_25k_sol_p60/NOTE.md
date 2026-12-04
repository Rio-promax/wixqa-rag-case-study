# 36 · v4.5 Top-5 放开全文 + 25K 封顶（`gpt-6.1-sol` + `deep_v2`，实测 CR）

- **日期**：2026-11-27
- **等级**：L1（probe60 固定 60 题；相对 R35 的唯一自变量是上下文 `ctx_v4_4` → `ctx_v4_5`，Prompt/模型/评委/max_tokens 全部冻结）
- **状态**：已完成并归档；**未跑 `holdout140`**，等用户确认
- **只读基线**：`agent/agent13/agent.py` sha256 前缀 `7a850e161b98`（未改；执行版 `src_sha=562d2b4fb0c0` 为 `deep_v2` 运行时注入）；`data/raw/*`、既有 `runs/**/*.jsonl`、既有缓存 `ctx_v4_4_p60.jsonl`、`src/metrics.py` judge prompt、`run_agent13.py` 的 `DEEP_PROMPT_REPLACE` / `DEEP_V2_PROMPT_REPLACE` 均未改

## 冻结配置

| 项 | 值 |
|---|---|
| 题集 | `runs/index/probe60.jsonl`（60 题） |
| 上下文 | `data/cache/ctx_v4_5_top5_25k_p60.jsonl`（Top-1~5 放开全文 + 排名 6-10 短文放开，单篇 ≤12,000 字，总 `sum(len(text))+n_docs-1 ≤ 25,000`；Doc 6–10 原切片只增不删） |
| 作答 | `gpt-6.1-sol` @ WAN，`--prompt-mode deep_v2 --max-tokens 1500 --escalation bypass` |
| 评委 | `gpt-6.1-sol` @ WAN，`judge_samples=3`、`g_samples=1`、**未加 `--skip-cr`（CR 实测）** |
| 构建脚本 | 新增 `src/build_ctx_top5_25k.py`（不碰 `build_v4_ctx.py`）；汇总脚本 `src/r36_report.py` |

## 阶段 1：离线关卡（全过）

| 关卡 | 结果 |
|---|---|
| n == 60 | **PASS**（60） |
| all_hit == 52/60（0 新增掉榜） | **PASS**（52/60；`article_id` 与 v4.4 逐位相同） |
| 总字符 ≤ 25,000 | **PASS**（超预算 0 题，max=24,999） |
| 同篇区间重叠 == 0 | **PASS**（max=0） |
| 平均总字符 / 平均金标字符 | 23,060.0（v4.4 11,270.9）/ **4,409.9**（v4.4 1,725.5，Δ +2,684.4） |
| B 类 19 题（21 篇金标短文 ≤2,500 字）题级全文覆盖 | v4.4 **15/19 (78.9%)** → R36 **19/19 (100%)** |
| retrieval_recall（离线） | 0.9028 |

扩充统计：full 180 篇 / partial 35 篇 / fallback 65 篇；B 类预算预留使排名 6–10 的短文金标也能放开。

## 阶段 2：端到端与补评

- 主 run `v4_5_top5_25k_sol_deepv2.jsonl` 跑完后发现 **25 题连续区间遇网络中断**（`0093`–`0164`，`APIConnectionError`，空答案）；网络恢复后用**完全相同参数**仅对这 25 题补跑，落 `v4_5_top5_25k_retry25.jsonl`（err=0、评分齐全）。
- 原 jsonl **未覆盖**；合并结果写 `v4_5_top5_25k_sol_deepv2_final.jsonl`（60 题，err=0，F/CR/G 均非 null）。日志：`run.log`、`retry25.log`、`report.log`。

## 结果（从 final.jsonl 现算，见 `paired_report.md` / `metrics.json`）

- **质检**：60/60，`err=0`、缺评=0、`truncated=0`、`would_escalate` 见逐题记录。
- **主指标**：F **0.8510**（90% CI [0.7978, 0.8987]）/ **CR 0.9055**（[0.8597, 0.9452]）/ G **0.9720**（[0.9595, 0.9827]）；all_hit **52/60**、retrieval_recall **0.9028**。
- **成本**：平均 prompt 字符 **23,060.0**（v4.4 11,270.9 / R35 11,271）、平均 total token **8,393.1**（R35 6,787.6，**+1,605.6**；R32 3,097.6，+5,295.6）；延迟含一次 42 分钟网络卡顿，不宜与历史轮直接比。

## 配对检验（90% bootstrap CI，5,000 次，seed=0）

| 对照 | ΔF | 90% CI | ΔCR | 90% CI | 判定 |
|---|---:|---|---:|---|---|
| 32-v4.4 | **+0.1136** | [+0.0648, +0.1617] | **+0.0728** | [+0.0438, +0.1055] | F/CR 均不跨 0，**通过** |
| 14-4（6.1 SOL 重评） | **+0.1308** | [+0.0732, +0.1886] | **+0.0667** | [+0.0198, +0.1173] | F/CR 均不跨 0，**通过** |
| 35-sol-deepv2（严格单变量：只换 ctx） | +0.0201 | [−0.0162, +0.0539] | — | 该轮 `--skip-cr` | **无差异（CI 跨 0）** |
| 30-deep（原胜出配置） | **+0.1024** | [+0.0582, +0.1483] | — | 该轮 `--skip-cr` | 不跨 0，含跨模型/自评风险 |
| 06-R0（6.1 SOL 重评） | **+0.2301** | [+0.1670, +0.2958] | +0.1103 | [+0.0438, +0.1795] | 均不跨 0 |

- **CR 突破 90%：是**（0.9055，CI 下界 0.8597）；对 R32 +7.3pp、对 14-4 +6.7pp，均不跨 0。
- **F 未显著超过 R35**（+0.020，CI 跨 0）；即把上下文从 11.3K 扩到 25K 只换来 CR 突破，F 未兑现。
- **B 类 19 题**：金标全文覆盖 15/19 → 19/19；F（R35 同模型同 Prompt 基线）0.926 → 0.889（Δ −0.037，CI [−0.120, +0.015] 跨 0），CR 0.934 → 0.949（Δ +0.015，CI [−0.002, +0.040] 跨 0）。`0027` 全文覆盖补齐后 F 反而 0.800→0.000，需单独看答案与 Prompt 的交互。
- ⚠️ **同族自评风险**：作答与评委同为 `gpt-6.1-sol`，G=0.972；F/CR/G 绝对值含 self-preference 成分，跨模型对外定稿前需异构评委或 `qwen3.7-flash + deep_v2` 复核。

## 决定与停止点

- **CR 关卡通过**（首次实测 >90%），F 相对 R35 **无差异**，token +23.7%；按「成本–精度前沿」不据此改胜出配置，**R35 仍为 `deep_v2` 档当前最好，R30 仍是跨模型确认过的胜出配置**。
- **probe60 归档完毕即停止，未跑也不得提前跑 `holdout140`**，等用户确认下一步（异构评委复核 / `qwen3.7-flash + deep_v2` 对照 / 是否开 `holdout140`）。

## 产物

`runs/36_v4_5_top5_25k_sol_p60/{NOTE.md,run.log,retry25.log,report.log,qids_retry25.txt,v4_5_top5_25k_sol_deepv2.jsonl,v4_5_top5_25k_retry25.jsonl,v4_5_top5_25k_sol_deepv2_final.jsonl,paired_report.md,metrics.json}`；离线 `data/cache/ctx_v4_5_top5_25k_p60.jsonl`；脚本 `src/build_ctx_top5_25k.py`、`src/r36_report.py`。
