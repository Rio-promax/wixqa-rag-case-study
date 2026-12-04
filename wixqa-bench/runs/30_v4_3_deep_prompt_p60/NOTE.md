# 30 · v4.3 上下文 + deep Prompt（probe60 端到端）

- **日期**：2026-11-27
- **等级**：L1（probe60 固定 60 题）
- **脚本**：`src/run_agent13.py --ctx-file`（跳过检索）
- **主结果**：`runs/30_v4_3_deep_prompt_p60/deep_p60_sol.jsonl`
- **上下文**：`data/cache/ctx_v4_3_p60.jsonl`（与 R29 完全相同）
- **运行日志**：`runs/30_v4_3_deep_prompt_p60/run.log`

## 冻结条件（相对 R29 只有 Prompt 一个变量）

| 项 | 值 |
|---|---|
| 题集 | `runs/index/probe60.jsonl`（60 题） |
| 作答 | `qwen3.7-flash`（百炼，思考关闭，`max_tokens=800`） |
| 评委 | `<wanAPI gpt-6.1-sol>`，`judge_samples=3`、`g_samples=1`、**`--skip-cr`**（复用 R29 的 CR） |
| 检索 | 完全跳过（`--ctx-file`） |
| 上下文 | `ctx_v4_3_p60.jsonl`，与 R29 逐题逐字相同 |
| Prompt | `deep`（对齐产品/编辑器 + 完整保留步骤）；原 agent.py 不改 |
| 升级 | `--escalation bypass` |

## 结果（主结果：`deep_p60_sol.jsonl`，直接现算）

| 指标 | 30-deep | 29-default |
|---|---:|---:|
| **Factuality** | **0.7486** | 0.6931 |
| Groundedness | 0.8760 | 0.8368 |
| Context Recall | 复用 R29（本轮 `--skip-cr`，jsonl 为 null） | 0.7867 |
| all_hit（硬） | 0.850 (51/60) | 0.850 (51/60) |
| retrieval_recall | 0.8944 | 0.8944 |
| 平均 prompt 字符 | 8,078.1 | 8,078.1 |
| 平均 total token | 2,397.2 | 2,177.9 |
| 平均延迟 ms | 7,474 | 6,349 |
| `truncated` | **3** | 0 |

质控：60/60、`err=0`、缺评=0；评委 `gpt-6.1-sol`，F×3/G×1/`skip_cr=True`；上下文逐题逐字与 R29 相同（sha256 前缀 `461485b8ad96`），唯一变量是 Prompt 模式（`default` → `deep`）；`agent.py` sha256 前缀仍 `7a850e16`，执行版 src_sha 由 `3d7a18a6c825` 变为 `17ab4dfd0e1e`（Prompt 注入所致，非手改原文）。

### 配对检验（vs R29，同 60 题，90% bootstrap CI）

- **ΔF = +0.0556，90% CI [+0.0218, +0.0960] —— 不跨 0 → 通过（显著）**；涨 31 / 跌 13 / 平 16。逐题见 `paired_vs_29.md`。
- CR 按设计复用 R29，ΔCR = 0（不参与检验）；all_hit 51/60 与 R29 逐位相同。
- **truncated=3**（`0088` / `0106` / `0107`，均 `finish_reason=length`、`completion_tokens=800`），但三题 F 分别 0.65 / 0.533 / 0.533，均不低于 R29 同题，未拖累均值。
- **保守拒答**：按严格口径（明确表示信息不足/无法回答/文档未提及）检测，R29 与 R30 均为 **0/60**；宽口径的 "cannot" 命中只是正文里的条件说明，不算拒答。

## 判定

**R30 胜出**：主指标 F +5.56pp，90% CI 不跨 0；无保守拒答、G 同步上升。代价是 3 题截断、token +10%（平均 +219）、延迟 +18%。**保留 R30 作为 R31 JEV 叠加的基线配置**；R29 保留为 default 基线。

## 成本（参考单价，非网关账单）

作答 token 日志真数 114,819 输入 / 29,010 输出，评委 800,586 输入 / 15,652 输出；按仓库参考单价折算：作答 ¥0.04 + 评委 ¥0.68 ≈ **¥0.72/60 题**。

## 产物

- `runs/30_v4_3_deep_prompt_p60/deep_p60_sol.jsonl`（主结果）、`run.log`、`paired_vs_29.md`
