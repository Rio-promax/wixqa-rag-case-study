# R44 · v4.7 原命中正文保留 + 锚点邻接扩充（2026-12-02，probe60_v2 离线）

## 问题与边界

以 R38 Arm B 的 v4.7 正文为 A，构建仅追加完整原文句段的 B：扩充时保留每篇 v4.7 正文原样，按照 R41 的锚点定位思路从同篇 KB 向邻近边界扩展。固定题集、文章名单与顺序、目录、`OVERVIEW_PENALTY=0.03`、单篇上限及 20,000/22,000 总预算。无检索/重排重算、无模型调用、无篇内按金标补选，也没有读取剩余 80 题。

## 实际构建与核验

- 输入：`data/cache/ctx_v4_7_compact_struct_p60v2.jsonl`；题集：`runs/index/probe60_v2.jsonl`；KB 与 doctype 资产只读。
- 60/60 qid 顺序一致；逐题 article_id 集合和排序一致；overview 文本原样一致。实际入模的 `contexts[]` 与对应 `items[].text` 逐条相同。
- 每篇候选正文都以 v4.7 正文为逐字前缀；60 题正文删除 0。追加 20 个完整来源句段，覆盖 6 题 / 6 篇文档；每段均在同一 article_id 的 KB 中完整存在。没有裁句或截断新增片段。
- 正文最大值 **19,998 / 20,000**，总上下文最大值 **21,473 / 22,000**，超限均为 0。

## 指定证据结果

| qid | 核验 | 结果 |
|---|---|---|
| 0031 | `Expires in / Expired / Final / Accepted / Disputed / Lost / Won` 七个状态标签 | **未过：Doc 1 为 overview，v4.7 单篇软上限 3,800；候选到 3,789 字。状态区从原文偏移 7,005 开始，Doc 1 仍为 0/7。** 整题正文仍有 4,150 字聚合余量；卡点是固定单篇 overview 上限。提高该上限或跨段选补才能命中目标，但会超出本轮冻结参数/禁止篇内补选的范围。 |
| 0023 | Doc 1 的 `Customer Care` 原命中证据 | **通过：完整保留**；该证据原本就在 v4.7 正文种子中。 |
| 0180 | `You can only apply filters and sorts to datasets that are set to the Read or Read & Write mode.` | **通过：完整权限句逐字保留**；原句未被锚点拼接切断。 |

## 60 题变化扫描

逐题对照实际输入：没有正文删除、文章重排或目录变化。20 个追加句段仅出现在 `0031/0056/0078/0112/0183/0193`；其余 54 题正文与 v4.7 完全一致。新增段落按完整来源句/操作段落拼入，无条件或步骤被裁去。逐题句段见 `offline_compare.md`。

## 判定

| 修复/保留 | 未修复或回退 | 关卡 |
|---|---|---|
| `0023` Customer Care 保留；`0180` 权限完整句保留；60 题原正文全部保住 | `0031` 未恢复到 7/7；没有相对 v4.7 的正文删除回退 | **部分通过**：题集/排序/保留/句段/总预算通过；指定 `0031` 证据目标失败，因此整体目标未过。 |

本轮只验证离线上下文装配，没有生成答案或调用评委；不报告 F / CR / G，也不推断端到端效果。候选是独立归档文件，不覆盖历史缓存。胜出配置不变。

## 产物

- `candidate.jsonl`：60 题 B 臂实际上下文
- `build_candidate.py`：离线构建器
- `compare_candidate.py`：逐题核验器
- `build_audit.json`：预算与种子保留机器摘要
- `offline_compare.md`：三道定向证据、所有追加句段及逐题删除/拼接/预算核验
- `build.log`、`compare.log`：执行输出
- `SHA256SUMS.txt`：基线和候选哈希

运行命令：

```powershell
.venv312/Scripts/python.exe runs/44_anchor_preserve_p60v2/build_candidate.py
.venv312/Scripts/python.exe runs/44_anchor_preserve_p60v2/compare_candidate.py
```
