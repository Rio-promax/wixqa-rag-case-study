# 42 · 升级版 JEV 二级人工通路离线验证（120 题，仅 JEV）

- **日期**：2026-11-30
- **等级**：L0/L1 机制验证（只调 JEV；无检索、无重建上下文、无作答/评委 LLM）
- **状态**：三臂完成并归档；**未跑剩余 80 题，未改胜出配置，等待用户确认**
- **只读核对**：`agent/agent13/agent.py` sha256 前缀未变；`data/raw/*`、既有 `runs/**/*.jsonl`、`data/cache/*`、`src/jev_client.py`、`src/eval_jev_routing.py`、`src/run_agent13.py`、`src/metrics.py` 均未改。新增 `src/eval_jev_routing_v2.py` 与本目录产物。

## 1. 冻结数据与跑前断言

| 项 | 值 |
|---|---|
| probe60 | `runs/37_v4_6_struct_25k_sol_p60/v4_6_struct_25k_sol.jsonl`（60 题） |
| probe60_v2 | `runs/38_p60v2_ab/armB_v4_7_struct_final.jsonl`（60 题） |
| 断言 | n=120、qid 交集 0、error 全空、answer/question 非空、F/CR/G 无缺失；F=0.8792 / CR=0.8994 / G=0.9728；F<0.7 16 题（F<0.5 6 题）、CR<0.6 10 题 —— **全部通过** |
| 上下文 | 两份 jsonl 的 `contexts[0].text` 均含 `=== Candidate Documents ===`；每题 3–10 篇 doc（并非恒 10 篇），Arm S 只保留实际存在的 Doc 1..min(5,N) 正文 |
| 送达 JEV 的 state | 仅 `customer_question` / `evidence_context`（`contexts[].text`）/ `draft_answer`（仅 Arm P/S）；无 qid、金标、metrics、评委 reason |
| Python | `wixqa-bench/.venv312/Scripts/python.exe` |

**自评风险**：F/CR/G 均来自 `gpt-6.1-sol` 同族评委，存在 self-preference。本报告全部 `F@Auto` 只作臂间相对比较，不作无偏对外水位宣称。

## 2. 冒烟与 Schema 兼容性

- 2 题：最长 `evidence_context` `expertwritten-0076`（25,002 字符，F=0.96）与已知低分错题 `expertwritten-0027`（24,989 字符，F=0.00）。
- 完整原始 JSON 见 `smoke.log`。JEV `jev-1.14.0` **原生接受** `score`（含 `score` / `probabilities` / `confidence` / `legend`）、`choice`（含 `choice` / `probabilities` / `confidence`）、5 个带正反 `criteria` 的 `noul`（返回 `noul` 数值）；无 400/413/422/截断/超时，**未触发兼容降级预案**。
- 冒烟数值：0076 `score=2.46` / `p_auto=0.89` / 5 个 noul = 0.76, 0.77, 0.68, 0.03, 0.04；0027 `score=2.21` / `p_auto=0.79` / noul = 0.51, 0.64, 0.55, 0.03, 0.04。已知零分题仍被 JEV 默认判 `auto_send`，提示默认决策点区分度不足。
- DNS：`jevtypesafeai.com` 在本机 `getaddrinfo failed`，在 `eval_jev_routing_v2.py` 进程内回退到 `104.21.9.222`，Host/SNI/证书校验仍用原域名；`jev_client.py` 未改。

## 3. 三臂执行情况

| 臂 | state | questions | 产物 | n | 失败 |
|---|---|---|---|---:|---:|
| P 主方案 | 含 `draft_answer` | 7 项（1 score + 1 choice + 5 noul） | `jev_armP_post_120.jsonl` | 120/120 | 0 |
| C 前置对照 | 无 `draft_answer` | 5 项（前置口径） | `jev_armC_pre_120.jsonl` | 120/120 | 0 |
| S 上下文瘦身 | 同 P，仅压缩 evidence | 7 项 | `jev_armS_post_top5_120.jsonl` | 120/120 | 0 |

每题 1 次 JEV 调用，共 360 次，timeout 120s、指数退避重试、按 qid 断点续跑；无缺题。

## 4. 结果（全部从 jsonl 现算；详见 `routing_report.md` / `metrics.json`）

### 4.1 排序区分度（固定风险分）

| 臂 | AUROC(F<0.7) | 90% CI | AUROC(F<0.5) | AUROC(CR<0.6) | Spearman(risk,-F) |
|---|---:|---|---:|---:|---:|
| P | 0.6878 | [0.5708, 0.7981] | 0.6623 | 0.6627 | 0.192 |
| C | **0.7410** | [0.6204, 0.8516] | **0.7836** | **0.6973** | 0.273 |
| S | 0.6815 | [0.5638, 0.7893] | 0.7251 | 0.6286 | 0.219 |

单指标基线（F<0.7）：P `score_only` 0.7419 / `choice_only` 0.6818；C 0.8017 / 0.7728；S 0.7034 / 0.6668。**零拟合复合分并未超过单指标 score，且折外选模板时 score_only 反复胜出。**

配对 ΔAUROC（5,000 bootstrap，seed=0）：P−C 在 F<0.7 为 −0.0532 `[-0.1177,+0.0109]` 跨 0；在 F<0.5 为 **−0.1213 `[-0.2042,-0.0367]` 不跨 0（C 更好）**。P−S 在 F<0.5 为 −0.0629 `[-0.1185,-0.0129]` 不跨 0（S 更好）；其余跨 0。

### 4.2 Coverage × Quality（含硬红线）

风险分位数给出「目标 Coverage」，但 `product_editor_match<0.5` / `requires_account_or_human_action>0.5` 强制转人工，**实际放行率仅 10%–32%**，红线主导。默认 `p_auto>=0.5` 放行率高得多：P 108/120、F@Auto 0.8795、低分拦截召回 0.125；C 107/120、0.9009、0.375；S 87/120、0.9103、0.500。

折外（双向跨集，train 选模板/阈值 → 冻结测另一半）汇总：

| 臂 | 目标 Coverage | 实际放行 | F@Auto | 低分拦截召回 |
|---|---:|---:|---:|---:|
| P | 75% / 80% / 85% | 23 / 18 / 15 | 0.9319 / 0.9519 / 0.9422 | 0.938 / 1.000 / 1.000 |
| C | 75% / 80% / 85% | 21 / 15 / 13 | 0.9449 / 0.9696 / 0.9777 | 0.938 / 1.000 / 1.000 |
| S | 75% / 80% / 85% | 23 / 21 / 19 | 0.9216 / 0.9195 / 0.9675 | 0.938 / 0.938 / 1.000 |

5-fold 分层折外：单折 held-out AUROC 0.373–0.967，阈值稳定性不足。严重漏放在 80% 点仅 P/S 有 `expertwritten-0196`（F=0.20、CR=0.10、score=2.72、p_auto=0.97），JEV 未识别。

### 4.3 A 类 vs B 类

A 类（CR<0.75 且 F<0.7）10 题，B 类（CR≥0.75 且 F<0.7）6 题。固定风险分@80%：P 拦 A 8/10、B 6/6；C 拦 A 9/10、B 6/6；S 拦 A 9/10、B 6/6。**Arm P 相对 Arm C 在 B 类多拦住 0 题**。JEV 默认决策点：P B 类 0/6、C 2/6、S 4/6 —— 后置草稿质检在默认点上反而更差。

### 4.4 16 道低分题与误拦

- 逐题表见 `routing_report.md` §5；80% 点 `expertwritten-0196`、`expertwritten-0183` 漏放，其余 14 题被拦。
- `escalation_reasons` 高频为 `PRODUCT_EDITOR_MISMATCH`；`NONE` 表示原子探针未触发、由风险分阈值转人工，非漏标。高分误拦率在 80% 点高达 0.759（P），误拦 Top-1 为 `expertwritten-0029`（F=1.0、CR=1.0、prod=0.44、acct=0.55）。

### 4.5 成本与延迟（从 `jev_raw.usage` 现算）

| 臂 | input token | output token | 合计 | 费用 USD | 平均延迟 |
|---|---:|---:|---:|---:|---:|
| P | 756,454 | 19,728 | 776,182 | $0.3178 | 882 ms |
| C | 665,472 | 14,332 | 679,804 | $0.2796 | 875 ms |
| S | 633,592 | 19,812 | 653,404 | $0.2662 | 905 ms |
| 合计 | 2,055,518 | 53,872 | 2,109,390 | **$0.8635** | — |

## 5. 决定与停止点

- JEV 升级版原语（score / choice / criteria-noul）在本环境全部可用；三臂 360/360 成功。
- **后置草稿质检未证明优于纯前置证据判别**：P 的整体 AUROC 低于 C，严重错答 AUROC 显著低于 C，B 类拦截不增反降（默认点 0/6 vs 2/6）。
- 硬红线过强、实际放行率远低于目标；复合分不如 score_only；折外阈值跨折不稳定。**不建议冻结阈值进入 80 题盲测**。
- 下一步建议（待用户确认）：① 降低红线强度或改为只作诊断标签，重做阈值网格；② 以 `score_only` 为基线重新做折外标定；③ 若仍无稳定增益，停止 JEV 人工通路线上化讨论。
- 本轮无新端到端作答 run、无金标更新；胜出配置不变；**剩余 80 题严格未触碰**。

## 6. 产物

`runs/42_jev_routing_v2_120/{NOTE.md,smoke.log,run.log,jev_armP_post_120.jsonl,jev_armC_pre_120.jsonl,jev_armS_post_top5_120.jsonl,routing_report.md,metrics.json}`；新增脚本 `src/eval_jev_routing_v2.py`。
