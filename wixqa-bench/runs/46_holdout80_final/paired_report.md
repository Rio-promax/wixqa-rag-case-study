# R46 · 剩余 80 题一次性最终盲测（holdout80）

- 题集：`runs/index/holdout80.jsonl`（200 − probe60 − probe60_v2，n=80；与两批 qid 交集均为 0，全部在 06-R0 200 题内）。
- 主线冻结配置：R38 Arm B 的 `v4.7_compact_struct` ctx（纯正文 ≤20,000 / effective ≤22,000）+ `deep_v2_struct` Prompt + `gpt-6.1-sol` 作答（`--max-tokens 1500 --escalation bypass`）。
- 主验收评委：`qwen3.8-flash` **F×3 / G×3 / CR×1（实测）**；06-R0 同为 `qwen3.8-flash`×3，按 qid 切同 80 题配对。
- 附加 Arm C：R42 Arm C 前置 JEV 每题 1 次；**取消全部硬红线**，`score_only = 1 - overall_readiness/3`，冻结 τ = **0.4167**；τ 未看盲测结果调整。
- 所有数字从 jsonl 现算；配对/AUROC bootstrap 5,000 次，`np.random.default_rng(0)`，90% percentile CI。

## 0. 跑前/跑后校验

- 题数：main 80/80、Arm C 80/80；评委字段 `qwen3.8-flash` F=3/G=3/CR=1；无 error、空答、缺评、`judge_error`。
- 上下文硬关卡：max 正文 20,000 ≤ 20,000；max effective 21,371 ≤ 22,000；超限 0 题。
- trunc 0；avg prompt_chars 18,240.0；judge token in/out 1,678,513/27,821。

## 1. 主线纯 RAG（80 题）

| 指标 | 值 | 90% CI |
|---|---:|---|
| Factuality (F) | 0.9242 | [0.8906, 0.9548] |
| Groundedness (G) | 0.9944 | [0.9915, 0.9971] |
| Context Recall (CR) | 0.9494 | [0.9150, 0.9788] |
| all_hit | 0.8500 | [0.7875, 0.9125] |
| retrieval_recall | 0.8958 | [0.8458, 0.9417] |
| avg total tokens | 8,683.5 | — |
| avg latency ms | 27,857.6 | — |

## 2. 同尺子配对：终版 − 06-R0（同 80 题）

| 指标 | 终版 | 06-R0 | Δ | 90% CI | 涨/跌/平 | 判定 |
|---|---:|---:|---:|---|---|---|
| factuality | 0.9242 | 0.8290 | +0.0952 | [+0.0490, +0.1446] | 42/11/27 | 通过 |
| groundedness | 0.9944 | 0.9479 | +0.0465 | [+0.0265, +0.0696] | 29/4/47 | 通过 |
| context_recall | 0.9494 | 0.9012 | +0.0481 | [-0.0031, +0.1006] | 14/5/61 | 无差异（CI 跨 0） |

## 3. 附加 Arm C 前置路由（τ=0.4167 冻结 OOF，取消硬红线）

- 风险分 `score_only = 1 - overall_readiness/3`；`AUTO_SEND iff score <= 0.4167`；无 product/account 硬红线。
- AUROC(F<0.7) = **0.6836** [0.4105, 0.9468]（正类 6/80）；AUROC(F<0.5) = **0.6520** [0.3189, 0.9749]（正类 5/80）。
- 实际 Coverage = **61/80 (76.2%)**；F@Auto = **0.9527**；ΔF@Auto = 0.0286；F@Escalate = 0.8325。
- F<0.7 拦截 **4/6**（0.6667）；F<0.5 拦截 **3/5**（0.6000）。
- 严重漏放 qid（F<0.5 仍放行）：expertwritten-0037, expertwritten-0171。

| qid | F | readiness | score_only | auto_send |
|---|---:|---:|---:|---|
| expertwritten-0171 | 0.0000 | 2.66 | 0.1133 | 是 |
| expertwritten-0037 | 0.4000 | 2.49 | 0.1700 | 是 |

## 4. 封板说明

- 80 题只跑一次；本报告为无偏验收记录，不因结果回头改 Prompt / ctx / 评委 / τ。
- Arm C 为冻结 OOF 阈值的事后盲测观测，不作为主线配置的组成部分。
- 基线 06-R0 与主线的 F/G 两侧同为 `qwen3.8-flash`×3，CR 两侧均为原记录实测值。
