# 46 · 剩余 80 题一次性最终盲测（holdout80，冻结终版配置 + 无偏验收）

- **日期**：2026-12-03
- **等级**：L2 最终验收（200 题 = probe60 60 + probe60_v2 60 + holdout80 80；本轮首次且唯一一次开跑最后 80 题）
- **状态**：已完成、已归档、**封板结项**。无论结果如何不再改 Prompt / ctx / 评委 / τ，也不重跑本 80 题。
- **只读核对**：`agent/agent13/agent.py` sha256 前缀仍为 `7a850e16`；`data/raw/*` 四个文件哈希与跑前一致；既有 `runs/**/*.jsonl` 未覆盖。新增脚本仅在 `src/`，新增目录 `runs/46_holdout80_final/`。

## 1. 题集与跑前断言（`preflight.json`）

- 从 `data/raw/wixqa_expertwritten.jsonl` 200 题剔除 `runs/index/probe60.jsonl` 与 `runs/index/probe60_v2.jsonl` 的 qid，按 idx 升序生成 `runs/index/holdout80.jsonl`（字段 `qid/idx/r0_f/n_gold`；首 `0001`、末 `0191`）。
- 断言全过：n=**80**；唯一 80；与两批已用题集 qid 交集均 **0**；**80/80** 均在 `runs/06_R0_rebaseline/r0_ew200.jsonl`；06-R0 同 80 题 F 均值 **0.8290**（`qwen3.8-flash`×3）。
- 冻结文件 sha256-16：agent `7a850e161b98dfc8`；raw KB `4bb46e4975a758b5`；raw QA `fe0f992866cef13e`；paper txt `731bf98d5d19f926` / pdf `477bbfe6f63d2180`。

## 2. 冻结配置（全量不调参）

| 项 | 值 |
|---|---|
| 上下文 | R38 Arm B 规则复刻：`ctx_v4_7_compact_struct_holdout80`（v4.4 离线 Top-10 之上，overview 软降权 0.03、marketing 不放开、overview 3,800 / 单篇 8,000 封顶、三轮均衡配额；`BODY_BUDGET=20,000`、`MAX_EFFECTIVE_CHARS=22,000`）；新脚本 `src/build_ctx_v4_7_compact_struct_holdout80.py` 只改路径与 n=80 断言 |
| Prompt / 作答 | `--prompt-mode deep_v2_struct`；`gpt-6.1-sol` @ WAN，`--max-tokens 1500 --escalation bypass`，加 `--ctx-file` 跳过在线检索 |
| 主验收评委 | `qwen3.8-flash` @ 百炼，**F×3 / G×3 / CR×1（实测，未 skip）**；06-R0 同为 `qwen3.8-flash`×3，配对时按 qid 切同 80 题 |
| 附加 Arm C | R42 Arm C 前置 JEV Schema（state 无草稿）；每题 1 次 `jev-1.14.0`；**取消全部硬红线**；`score_only = 1 - overall_readiness/3`；冻结 τ = **0.4167**，未看盲测结果调阈值 |

**离线关卡**（`build_ctx_v47.log`）：n=80；v4.4/v4.7 all_hit **68/80 一致**；max 正文 **20,000 ≤ 20,000**、max effective **21,371 ≤ 22,000**、超限 0；同篇重叠 0；平均纯正文 16,989.8、含目录 18,240.0 字符；retrieval_recall 0.8958；B 类（金标短文进 Top-10）33 题 / 34 篇，全文覆盖 26/33 → **32/33**。

## 3. 冒烟（2 题：`0171` 低分 / `0175` 高分）

- 问答 2/2、评委 2/2、Arm C 2/2；无 error、空答、缺评、`judge_error`；max effective **21,366 ≤ 22,000**（`smoke2_qc.json`）。
- 冒烟评委：F=0.5500 / CR=1.0000 / G=1.0000，judge token 45,949；Arm C readiness 2.66/1.63、score 0.1133/0.4567、auto 是/否。冒烟 Arm C 结果直接写入最终 JEV 文件，全量只续跑其余 78 题（累计 **80 次成功评估**）。

## 4. 执行与断点补跑

- 主问答 80/80：7 题遇 `APIConnectionError`（`0041/0042/0043/0135/0151/0163/0172`）；原 `holdout80_answers.jsonl` **未覆盖**，同参只补跑这 7 题到 `holdout80_answers_retry.jsonl`（7/7 成功），由 `src/r46_merge_answers.py` 合并为 `holdout80_answers_final.jsonl`。
- 评委 80/80：从 final 答案文件只重评，F×3/G×3/CR×1；judge token in/out **1,678,513 / 27,821**。
- Arm C：一次 TLS 握手抖动（`UNEXPECTED_EOF_WHILE_READING`）后续跑成功；`jev_armC_holdout80.jsonl` 80/80，τ/红线字段逐题校验通过。
- 终检 `final_qc.json`：err 0、空答 0、缺评 0、`judge_error` 0、trunc 0、max effective 21,371。

## 5. 结果（从 jsonl 现算，见 `paired_report.md` / `metrics.json`）

### 主线纯 RAG（80 题）

| 指标 | 值 | 90% CI |
|---|---:|---|
| F | **0.9242** | [0.8906, 0.9548] |
| G | **0.9944** | [0.9915, 0.9971] |
| CR（实测） | **0.9494** | [0.9150, 0.9788] |
| all_hit | 0.8500（68/80） | [0.7875, 0.9125] |
| retrieval_recall | 0.8958 | [0.8458, 0.9417] |
| avg total tokens | 8,683.5 | — |
| avg latency | 27,857.6 ms | — |

**同尺子配对（终版 − 06-R0，同 80 题，5,000 次配对 bootstrap / seed 0 / 90% CI）**：

| 指标 | 终版 | 06-R0 | Δ | 90% CI | 涨/跌/平 | 判定 |
|---|---:|---:|---:|---|---|---|
| F | 0.9242 | 0.8290 | **+0.0952** | [+0.0490, +0.1446] | 42/11/27 | **通过** |
| G | 0.9944 | 0.9479 | **+0.0465** | [+0.0265, +0.0696] | 29/4/47 | **通过** |
| CR | 0.9494 | 0.9012 | +0.0481 | [−0.0031, +0.1006] | 14/5/61 | 无差异（CI 跨 0） |

### 附加 Arm C（τ=0.4167 冻结 OOF，无硬红线）

- AUROC(F<0.7) **0.6836** [0.4105, 0.9468]（正类 6/80）；AUROC(F<0.5) **0.6520** [0.3189, 0.9749]（正类 5/80）；正类少、CI 宽。
- 实际 Coverage **61/80 (76.2%)**；F@Auto **0.9527**、ΔF@Auto **+0.0286**、F@Escalate **0.8325**。
- F<0.7 拦截 **4/6**、F<0.5 拦截 **3/5**。
- 严重漏放（F<0.5 仍放行）：`expertwritten-0171`（F 0.0000、readiness 2.66、score 0.1133）、`expertwritten-0037`（F 0.4000、readiness 2.49、score 0.1700）。

## 6. 决定与封板

1. **主线验收通过**：未见题集上的异构评委 F 比 06-R0 高 **+9.5pp** 且 CI 不跨 0；G **+4.7pp** 不跨 0；CR 点估计 +4.8pp 但 CI 略跨 0，按红线记「无差异」，不夸大。
2. **Arm C 是冻结 OOF 阈值的盲测观测，不是主线配置**：AUROC 低于 R45 的 120 题标定值且 CI 很宽；实际放行 76.2% 偏离 80% 标定约 −3.8pp；两道严重错答漏放。**τ 不调整、不重标定**。
3. **封板**：最终配置为 R38 Arm B 的 v4.7_compact_struct ctx + `deep_v2_struct` + `gpt-6.1-sol` 作答；对外主验收口径为 `qwen3.8-flash` F×3/G×3/CR×1。80 题只跑这一次，跑完归档即结项。
4. 归档清单 5.2 全部执行；`ablation_matrix.md` 已重跑（无新端到端 run 的例外不适用，本轮有新 run）。

## 7. 产物

`runs/46_holdout80_final/{NOTE.md,preflight.json,qids_smoke2.txt,smoke2_answers.jsonl,smoke2_qwen38.jsonl,smoke2_answer.log,smoke2_judge.log,smoke2_armc.log,smoke2_qc.json,build_ctx_armB_v44.log,build_ctx_v47.log,qids_retry.txt,holdout80_answers.jsonl,holdout80_answers_retry.jsonl,holdout80_answers_final.jsonl,holdout80_qwen38.jsonl,jev_armC_holdout80.jsonl,run_main.log,run_retry.log,run_judge.log,run_armc.log,final_qc.json,paired_report.md,metrics.json,report.log}`；题集 `runs/index/holdout80.jsonl`；缓存 `data/cache/{ctx_v4_4_holdout80.jsonl,ctx_v4_7_compact_struct_holdout80.jsonl,rerank_v4_4_holdout80.jsonl,rerank_v4_4_intra_holdout80.jsonl,v4_4_metrics_holdout80.json}`；新增脚本 `src/r46_preflight.py`、`src/build_ctx_v4_7_compact_struct_holdout80.py`、`src/r46_armc_holdout80.py`、`src/r46_merge_answers.py`、`src/r46_qc.py`、`src/r46_report.py`。所有数字以 `paired_report.md` / `metrics.json` 从 jsonl 现算为准。
