# 43 · 后置验证拦截对比：JEV 逆向改问法（Arm J2）vs 轻量 LLM 质检（Arm L1），120 题

- **日期**：2026-11-30
- **等级**：L0/L1 机制验证（只调 JEV 120 次 + 异构 LLM 120 次；无检索、无重建上下文、无作答/评委 LLM）
- **状态**：两臂完成并归档；**未跑剩余 80 题，未改胜出配置，等待用户确认**
- **只读核对**：`agent/agent13/agent.py`、`data/raw/*`、既有 `runs/**/*.jsonl`、`data/cache/*`、`src/jev_client.py`、`src/eval_jev_routing*.py`、`src/run_agent13.py`、`src/metrics.py` 均未改。新增 `src/eval_post_verifier_120.py` 与本目录产物。

## 1. 冻结数据与跑前断言

| 项 | 值 |
|---|---|
| probe60 | `runs/37_v4_6_struct_25k_sol_p60/v4_6_struct_25k_sol.jsonl`（60 题） |
| probe60_v2 | `runs/38_p60v2_ab/armB_v4_7_struct_final.jsonl`（60 题） |
| 断言 | n=120、qid 交集 0、error 全空、answer/question 非空、F/CR/G 无缺失；F=0.8792 / CR=0.8994 / G=0.9728；F<0.7 16 题（F<0.5 6 题）—— **全部通过** |
| 对照基线（只读） | `runs/42_jev_routing_v2_120/jev_armP_post_120.jsonl`，风险分取 `score_only = 1 - overall_readiness/3`（R42 折外反复胜出的口径） |
| 送达验证器的 state | 仅 `customer_question` / `evidence_context`（`contexts[].text` 拼接）/ `draft_answer`；脚本对 6 类禁词与 `expertwritten-` qid 标签做 serialized 断言，无金标 / metrics / 评委 reason |
| 路由口径 | 最终只有 `AUTO_SEND` / `ESCALATE_TO_HUMAN` 两档；**取消 R42 硬红线**，按连续风险分排序使实际放行率 == 目标 Coverage（70/75/80/85/90%） |
| Python | `wixqa-bench/.venv312/Scripts/python.exe` |

**自评风险**：F/CR/G 来自 `gpt-6.1-sol` 同族评委；本报告全部 `F@Auto` 只作臂间相对比较，不作无偏对外水位宣称。

## 2. 冒烟与连通性

- 2 题：`expertwritten-0076`（F=0.96，25,002 字符）与 `expertwritten-0027`（F=0.00，24,989 字符）。
- J2 逆向问法：`0076 defect_severity=0.93 / p_auto=0.74`；`0027 defect_severity=1.58 / p_auto=0.52` —— **零分题缺陷分高于满分题，方向正确**，无 400/413/422/截断；DNS 进程内回退 `104.21.9.222`（Host/SNI/证书校验不变），`jev_client.py` 未改。
- L1：`deepseek-ai/DeepSeek-V4.1-Flash`（项目口径 deepseek-flash，与评委 6.1 SOL 严格异构），`temperature=0`、`max_tokens=300`、显式关思考（`enable_thinking=False` + `thinking.type=disabled`）；0076 `risk=4 / OMITTED_ITEMS / ESCALATE_TO_HUMAN`，0027 `risk=6 / MISSING_STEPS / ESCALATE_TO_HUMAN`，JSON 解析 2/2。
- 完整原始 JSON 见 `smoke.log`。

## 3. 执行情况

| 臂 | state | 验证器 | 产物 | n | 失败 |
|---|---|---|---|---:|---:|
| J2 改后置问法 | 同 R42 P（含 draft_answer） | JEV 6 项（1 score + 1 choice + 4 noul），逆向找茬 | `jev_post_v2_120.jsonl` | 120/120 | 0 |
| L1 轻量质检 | 同 J2 | DeepSeek-V4.1-Flash 短 JSON | `llm_post_verifier_120.jsonl` | 120/120 | 0（1 题重试 1 次后成功） |

J2 每题 1 次 JEV 调用；L1 每题 1 次 LLM 调用。`--resume` 按 qid 跳过已完成题；两臂 JSON 字段无缺失（J2 `defect_severity` 120/120、L1 `risk_score` 120/120）。

## 4. 三方对比结果（全部从 jsonl 现算；详见 `report.md` / `metrics.json`）

### 4.1 排序区分度（连续风险分，无硬红线）

| 臂 | AUROC(F<0.7) | 90% CI | AUROC(F<0.5) | AUROC(CR<0.6) | Spearman(risk,-F) |
|---|---:|---|---:|---:|---:|
| **P (score_only)** | **0.7419** | [0.6297, 0.8447] | **0.7851** | **0.7086** | 0.188 |
| J2 (defect_severity/3) | 0.6343 | [0.5202, 0.7476] | 0.6265 | 0.5255 | 0.230 |
| L1 (risk_score/10) | 0.6160 | [0.4963, 0.7359] | 0.7354 | 0.5150 | 0.173 |

配对 ΔAUROC（5,000 bootstrap，seed=0）：**J2−P 在 F<0.5 为 −0.1586 `[-0.3236,-0.0051]` 不跨 0（P 显著更好）**；J2−P 在 F<0.7 为 −0.1076 `[-0.2250,+0.0138]` 跨 0。L1−J2 在 F<0.5 为 +0.1089 `[-0.0128,+0.2386]` 跨 0；L1−P 在 F<0.7 为 −0.1259 跨 0。**逆向找茬问法没有带来区分度增益，反而在严重错答上显著劣于旧问法。**

### 4.2 真实 Coverage × Quality（实际放行 == 目标）

80% 放行点：P 96/120、F@Auto **0.8992**、低分拦截 6/16、严重 3/6；J2 96/120、0.8901、5/16、3/6；L1 96/120、0.8893、4/16、3/6。三臂在相同放行率下 **P 仍最好**，且三臂严重漏放均含 `0196`。

默认 route 决策点（非目标放行率，仅作对照）：P 108/120、F@Auto 0.8795、低分拦截 **2/16**；J2 71/120、0.8770、6/16；L1 仅 45/120、F@Auto **0.9068**、低分拦截 **12/16**、严重 5/6（仅漏 `0126`）。L1 默认点的召回高，但**靠极低放行率（37.5%）换来的**，不是同水位优势。

双向跨集折外（train 定阈值 → 冻结测另一半，80% 目标）：P 51/60 vs 43/60、J2 53/60 vs 42/60、L1 39/60 vs 59/60；测试实际放行与目标偏离大，低分拦截在两方向分别为 P 2/16 vs 5/16、J2 1/16 vs 4/16、L1 4/16 vs 1/16。**阈值跨集不稳定，不支持冻结进盲测。**

### 4.3 16 道 F<0.7 低分题与顽固题

- 三方在 80% 点全部漏放：`0196`（P/J2/L1 风险 0.093/0.293/0.400，L1 判 `OMITTED_ITEMS` 但分数不够）、`0126`（0.190/0.313/0.300）、`0183`（0.093/0.397/0.400）。
- `0144`（F=0.217）：J2/L1 拦住、P 漏放；`0027`（F=0.00）：80% 点三方全拦，但**默认 route 点 P/J2 均漏放**，只有 L1 拦住。
- L1 高频 `defect_type` 为 `OMITTED_ITEMS`（漏证据清单项），个别 `ACCOUNT_ACTION` 命中 `0031`（F=0.617）并拦住，但 L1 对 `0068`（F=0.647）给出 `NONE/risk=0` 的误放。
- 逐题三方表见 `report.md` §3。

### 4.4 成本与延迟（P/J2 费用取 JEV `usage.cost_usd`，L1 按硅基流动峰时刊例价估算）

| 臂 | input token | output token | 合计 | 费用 USD | 平均延迟 |
|---|---:|---:|---:|---:|---:|
| P | 756,454 | 19,728 | 776,182 | $0.3178 | 882 ms |
| J2 | 731,734 | 17,716 | 749,450 | $0.3074 | 924 ms |
| L1 | 627,139 | 11,817 | 638,956 | $0.1858（¥1.34） | 2,156 ms |

L1 最便宜（约为 JEV 的 58%），但单题延迟约 2.3 倍。价格假设：¥2/M 输入、¥8/M 输出、¥0.04/M 缓存命中；USD 按 ¥7.2/$ 估算。

## 5. 决定与停止点

- **JEV 逆向找茬问法失败**：AUROC(F<0.7) 0.634 低于旧问法 0.742，严重错答 ΔAUROC 显著更差；2 题冒烟方向正确不能推广到 120 题。
- **轻量 LLM 异构质检未胜出**：同 Coverage 下 F@Auto、低分/严重拦截均不优于旧 `score_only`；默认点 12/16 的高召回伴随仅 37.5% 放行率，不是同水位增益。
- **取消硬红线后实际放行率已与目标一致**，但阈值跨集仍不稳定；三方在 80% 点都漏 `0196/0126/0183`，说明问题在证据/草稿本身，不在验证器问法。
- **不冻结阈值、不进 80 题盲测、不改胜出配置**；剩余 80 题严格未触碰。
- 可选后续（待用户确认）：① 停止后置验证拦截线上化讨论，回到证据侧（B 类 CR 缺失）修复；② 若继续，先解决 `0196/0126/0183` 这类证据漏项，再重做验证器标定。

## 6. 产物

`runs/43_post_verifier_jev_vs_llm_120/{NOTE.md,smoke.log,j2_run.log,l1_run.log,jev_post_v2_120.jsonl,llm_post_verifier_120.jsonl,report.md,metrics.json}`；新增脚本 `src/eval_post_verifier_120.py`。
