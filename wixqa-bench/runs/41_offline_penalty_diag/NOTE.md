# 41 · 小范围诊断：v4.9 组合候选离线证据 + 0056/0181 错漏复现

- **日期**：2026-11-29
- **等级**：L0 离线（A 部分）+ 原模型定点复现 12 次（B 部分，**不含评委、不产生 F/CR/G**）
- **状态**：已完成并归档。剩余 80 题未开跑；未发起新的 60 题端到端实验。
- **只读基线**：`agent/agent13/agent.py` 原文、既有 `runs/**/*.jsonl`、`data/raw/*`、
  `data/cache/ctx_v4_7_compact_struct_p60v2.jsonl`、`data/cache/ctx_v4_8_anchor_struct_p60v2.jsonl`、
  `docs/07_experiment_protocol.md`、judge prompt、`DEEP_V2_PROMPT_REPLACE` 均未改。

## 0. A 部分：v4.9 组合候选（离线、独立产物）

- 组合定义：`src/build_ctx_v49_anchor_penalty003_p60v2.py` = v4.8 锚点双向扩展源码副本，
  **唯一装配参数改动** `OVERVIEW_PENALTY 0.0 → 0.03`；另改输出路径为独立缓存，
  并把 v4.8 的「article_id 逐位相等」文末断言放宽为集合相等（与 v4.7 同口径，不改装配逻辑）。
  逐字差异见 `candidate_builder.diff`，构建日志见 `build_ctx_v49.log`。
- 产物：`data/cache/ctx_v49_anchor_penalty003_p60v2.jsonl`（新文件，未覆盖 v4.7 / v4.8）。
- 硬关卡（从实际产物现算，见 `offline_compare.md` 第 0 节）：n=60、all_hit 52/60 与 Arm A 一致；
  max body **20,000 ≤ 20,000**、max effective **21,476 ≤ 22,000**、超限 0；
  同篇重叠 0；原命中切片内容行留存 **2,891/2,891 = 100%**；
  `0031` 锚点文档 len 3,719、状态词 **7/7**；`0195` rank **7**、len 1,778（v4.7 rank 7 / 1,825）。

### 三道定向题（逐字片段见 `evidence_snippets.md`，人工核对见 `manual_review.md`）

| qid | v4.7 | v4.8 | v4.9 候选 | 判定 |
|---|---|---|---|---|
| `0031` | 金标 Doc1 3,408c，7 个状态词在 Doc1 均不可见（只在 Doc2/3/6/7 零星出现） | Doc1 3,719c，7/7 | Doc1 3,719c，7/7 | **保留**：恢复降权不破坏锚点双向扩展 |
| `0023` | Doc1 5,966c，`contact Wix Customer Care` 可见 | Doc1 5,465c，Doc1 不可见（仅 Doc8/10 泛化句） | Doc1 **6,043c**，`contact Wix Customer Care` 可见 | **恢复**：金标正文比 v4.7 还多 77c |
| `0180` | Doc1 4,036c，整句 `Read or Read & Write mode` 可见 | Doc1 4,107c，仅剩 `... & Write mode.` | Doc1 4,107c，同 v4.8 | **仍缺失**：金标 `3e67c735` 未进 Top-10；降权不修复区间拼接吞字 |

### 60 题差异扫描

`offline_compare.md` 第 2 节给出 60 行表格。自动标记：保留 28 / 恢复 3 / 回退 12 / 平 17；
人工核对（`manual_review.md`）后，相对 v4.8 的**真实金标正文回退 5 题**：
`0067`(6391→4299)、`0085`(3529→1350)、`0118`(3783→1332)、`0190`(5183→4257)、`0195`(7533→5550)，
其余 7 题为句子边界或金标未进池造成的文字变化，非关键证据回退。
恢复题：`0015`、`0023`、`0111`。**离线结果只说明模型能看到什么，不预测 F。**

## 1. B 部分：0056 / 0181 错漏诊断

### 1.1 输入差异（`badcase_input_diff.md`）

- `0056`：两轮均 10 篇、同为 `deep_v2_struct`、同为 `gpt-6.1-sol`；
  prompt_chars **11,945 → 12,415**；4 篇排序互换（Doc4↔5、Doc8↔9）；
  金标 Doc3 `78dc0abf` **3,326c → 3,796c**（正文逐字不同）；`...` 分隔符 0。
- `0181`：prompt_chars **13,927 两轮相同**，金标 Doc6 `56814096` 正文 924c 两轮逐字相同；
  排序变动 3 篇（Doc7/8/9 互换位置），正文逐字相同；`...` 分隔符 0。
- 记录值差异：`thinking` R38-B `auto` / R39 `off`；runner 中两者均为关闭思考，对 `gpt-6.1-sol` 无额外参数。
- 证据可见性（`evidence_checklist.md`，固定后才做新作答）：
  `0056` 的 E1–E4/E6–E8 在两轮输入均可见，E5「免费站无限」在两轮输入**均不可见**；
  `0181` 的 F1–F7 在两轮输入**均可见**（关键步骤/警告-错误区分均在 Doc3，两轮各 2,509c 逐字相同）。
  结论：两题的关键错漏不是「材料没喂进去」。

### 1.2 复现（12 次作答，`repeat_manifest.json`）

- 前置确认：每题两套输入从历史 ctx 缓存抽单行重建，`sum len(items[].text)` 与历史
  `prompt_chars` 四个组合**逐值相等**；模型 `gpt-6.1-sol @ https://api.dwai.cloud/v1`、
  `deep_v2_struct`、`max_tokens=1500`、`bypass`、`agent_src_sha=2615814bde24` 与历史一致。
- 用 `--no-judge` 不产生评委调用；每题每臂各 3 次，共 **12/12 成功**，无空答、无错误。
- 盲核（`repeat_audit.md`，同清单核对 2 历史 + 12 新答案）：

| 题 | 臂 | 错漏计数（4 条：1 历史 + 3 新） |
|---|---|---|
| 0056 | R38-B | 6 类全 0；臂内画像 1 种 |
| 0056 | R39 | 漏 Trash 1/4、矛盾「免费站无限」1/4、漏免费站上限 1/4——**全部来自历史那一条**，3 次新答案全对 |
| 0181 | R38-B | 无 live test 步骤 2/4、漏 Enter 键 2/4、漏 www 3/4、无警告/错误区分 3/4、漏具体错误链接 4/4 |
| 0181 | R39 | 无 live test 步骤 3/4、漏 Enter 键 2/4、漏 www 3/4、无警告/错误区分 4/4、漏具体错误链接 4/4 |

- **同一输入下结果会变**：两题两臂内部的错漏画像都不止 1 种（0056 R39 2 种；0181 两臂各 4 种）。
- **两个输入之间表现不同**：0056 的历史答案差异（R39 的 F 0.40 回撤）在 3 次同输入重跑中**未复现**；
  0181 的「漏警告/错误区分」「漏具体错误链接」在两臂都稳定出现，不能归因于 v4.7→v4.8 的排序变化。
- ⚠️ 每臂 3 次只用于坏例诊断；新答案未打分（无评委），不得据此计算 F、显著性或声称随机性被证明。

## 2. 决定与停止点

- 组合候选**能同时守住 0031 与恢复 0023**；不能补上 0180 的权限证据缺口。
- 下一步值得花算力的是：① 修 `0180` 类区间拼接吞字（锚点扩展遇到 `Read or Read & Write` 这类
  跨区间短句时保句而非按字符切），这是 0 元离线改动；② 让 `deep_v2_struct` 强制逐条核对金标要点
  （0056/0181 的漏项在输入里都可见，属生成侧漏项）。
- 不建议现在开剩余 80 题端到端：v4.8 相对 v4.7 主指标无差异，组合候选又会在 5 题上退回 v4.7 的金标可见量。
- 剩余 80 题仍未开跑；是否做 holdout / 异构评委复核由用户决定。

## 3. 产物

`runs/41_offline_penalty_diag/`：`NOTE.md`、`candidate_builder.diff`、`build_ctx_v49.log`、
`offline_compare.{md,json}`、`evidence_snippets.md`、`manual_review.md`、
`badcase_input_diff.md`、`evidence_checklist.md`、`repeat_manifest.json`、
`repeat_audit.{md,json}`、`repeat_driver.log`、12 × `repeat_*.jsonl` 与 12 × `repeat_*.log`、
`ctx_sub_*.jsonl`、`qid_*.txt`、`analyze.log`。
新增只读脚本：`src/build_ctx_v49_anchor_penalty003_p60v2.py`、`src/analyze_offline_penalty_diag.py`、
`src/analyze_badcase_inputs.py`、`src/repeat_badcase_answers.py`、`src/audit_repeat_answers.py`。
新缓存：`data/cache/ctx_v49_anchor_penalty003_p60v2.jsonl`。
