# 33 · v5 强模型直出 + JEV 证据充分性后置路由（probe60）

- **日期**：2026-11-27
- **等级**：L1（probe60 固定 60 题）；**阶段 2 为离线判别，不生成任何客服回复文本**
- **状态**：两阶段均完成并归档；**未跑 holdout140**，等用户确认
- **只读基线**：`agent/agent13/agent.py` sha256 前缀 `7a850e161b98`；执行版 src_sha `17ab4dfd0e1e`（deep Prompt 运行时注入）；`data/raw/*`、既有 runs jsonl、既有缓存、judge prompt、`jev_client.py`、`build_v4_ctx.py` 均未改

## 冻结配置与连通性

| 项 | 值 |
|---|---|
| 题集 | `runs/index/probe60.jsonl`（60 题） |
| 上下文 | `data/cache/ctx_v4_4_p60.jsonl`（复用 L1，跳过检索，11,270.9 字符/题） |
| 阶段 1 作答 | `gpt-6.1-sol` @ WAN，`--prompt-mode deep --max-tokens 1500 --escalation bypass` |
| 阶段 1 评委 | `gpt-6.1-sol` @ WAN，F×3 / G×1 / `--skip-cr`（CR 复用 R32 的 0.8327） |
| 阶段 2 | 每题 1 次 `jev_decide`（`jev-1.14.0`，3 个 `noul` 问项），无作答 LLM |
| Python | `wixqa-bench/.venv312/Scripts/python.exe`（3.12.0） |

- WAN 探测：首次 JSON-mode 请求返回 502（瞬时）；随即 `GET /models` 与 `gpt-6.1-sol` chat 探测均 200，之后全量运行正常。
- JEV DNS：`jevtypesafeai.com` 在本机 `getaddrinfo failed`（与 R31 相同）。在 `src/eval_jev_routing.py` **进程内** patch `socket.getaddrinfo`，失败时回退到 `104.21.9.222`；Host/SNI/证书校验仍用原域名，`jev_client.py` 未改。

## 阶段 1 结果（从 jsonl 现算）

产物：`runs/33_v5_sol_direct_p60/{v5_sol_deep_mt1500.jsonl,run.log,metrics.json,paired_vs_32_30_14_06.md}`。

- 质检：60/60，`err=0`、缺评 `0`、`truncated=0`、`finish_reason=stop` 全 60；作答/评委均 `gpt-6.1-sol`，`judge_samples=3`、`judge_g_samples=1`、`skip_cr=true`。
- 指标：F **0.7471** / G **0.9843** / CR `null`（复用 R32 **0.8327**）；all_hit **52/60**、retrieval_recall 0.9028、平均 3,591.6 token / 12,233 ms；评委 token in 490,382 / out 14,886。
- 配对（90% bootstrap CI，5,000 次；`src/paired_report.py`，因 CR 为 null 仅在进程内给 `fmt` 加了 None 显示保护，源码未改）：

| 对照 | ΔF | 90% CI | 判定 |
|---|---:|---|---|
| 32-v4.4 | +0.0097 | [−0.0357,+0.0516] | 无差异（跨 0） |
| 30-deep | −0.0016 | [−0.0551,+0.0474] | 无差异（跨 0） |
| 14-4 | +0.0269 | [−0.0291,+0.0823] | 无差异（跨 0） |
| 06-R0 | +0.1261 | [+0.0642,+0.1919] | 通过（不跨 0） |

- **同族自评风险**：作答与评委同为 `gpt-6.1-sol`，G=0.9843 远高于各基线 0.833–0.889，存在 self-preference；F/G 只作内部上限摸底，不得作为无偏对外结论，需异构评委复核。强模型直出**未显著超过 R30 / R32 / 14-4**；R30 仍是胜出配置。

## 阶段 2 结果（JEV 题级路由）

产物：`runs/33_v5_sol_direct_p60/{jev_routing_p60.jsonl,jev_run.log,jev_alignment_report.md}`；新增脚本 `src/eval_jev_routing.py`（`--smoke/--run/--report`）。

- 长度冒烟：题 `expertwritten-0076`，13,000 字符，返回 `is_sufficient=0.47 / is_partial_missing_branch=0.63 / is_insufficient_hard_case=0.30`，无长度超限；全量 60 题无缺失概率、每题 1 次调用、模型 `jev-1.14.0`。
- τ=0.5 路由：AUTO_ANSWER **15/60**，ESCALATE_TO_HUMAN **45/60**；45 题的 `escalation_reason` **全部为 `PARTIAL_MISSING_BRANCH`**，`INSUFFICIENT_HARD_CASE` **0 题**（两类标签在本数据上未形成区分，规格预期的第二类无法抽检）。
- 判别区分度（`p_sufficient` 越低＝材料越不足；AUROC 以低分为正类、分数用 `−p_sufficient`）：

| 目标 | Spearman | Pearson | AUROC | τ=0.5 低分拦截召回 |
|---|---:|---:|---:|---:|
| F < 0.7（阶段1） | 0.357 | 0.370 | 0.722 | 1.000 |
| CR < 0.6（R32） | 0.177 | 0.277 | 0.715 | 1.000 |

- 阈值扫描（Coverage × F@Auto）：

| τ | Coverage | F@Auto | 低F拦截召回 | 低CR拦截召回 |
|---:|---:|---:|---:|---:|
| 0.3 | 43/60 (71.7%) | 0.7878 | 0.412 | 0.333 |
| 0.4 | 33/60 (55.0%) | 0.8404 | 0.706 | 0.778 |
| 0.5 | 15/60 (25.0%) | 0.9120 | 1.000 | 1.000 |
| 0.6 | 7/60 (11.7%) | 0.9138 | 1.000 | 1.000 |
| 0.7 | 3/60 (5.0%) | 0.9500 | 1.000 | 1.000 |
| 0.8 | 0/60 (0%) | n/a | 1.000 | 1.000 |

- 标签抽检：PARTIAL 45 题中 **36/45** 满足代理判据 `CR ≥ 0.6`（主流程材料仍在），逐题证据（含 `factuality_reason` / `context_recall_reason`）见 `jev_alignment_report.md` §4；INSUFFICIENT 0 题，无法抽检。代理判据非人工金标；F@Auto 受同族自评抬高，不可直接当产品水位。

## 决定与停止点

- 阶段 1 未显著胜出任何强基线，阶段 2 的高 F@Auto 伴随 Coverage 25%（τ=0.5）且自评风险未排除；**R30 仍为最终胜出配置**，JEV 后置路由仅作归档观察，不改检索/上下文。
- **probe60 两阶段归档完毕即停止，未跑也不得提前跑 holdout140**，等用户明确确认。

## 归档备注

- `src/ablation.py` 重跑命令为 `.venv312/Scripts/python.exe src/ablation.py --out index/ablation_matrix.md`（脚本自身会再拼一次 `runs/`）。
- 矩阵会扫描 `runs/**/*.jsonl`，因此 `jev_routing_p60.jsonl` 会出现一行无 F/CR/G 的非端到端记录（指标列 `—`）；端到端行是 `v5_sol_deep_mt1500.jsonl`。
