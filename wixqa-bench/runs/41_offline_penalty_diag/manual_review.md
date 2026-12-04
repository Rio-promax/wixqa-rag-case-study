# A3 人工核对：候选相对 v4.8 的可疑回退

口径：只对 `runs/41_offline_penalty_diag/offline_compare.json` 中 12 个自动标为「回退」的题逐条核对。
核对方法：把 v4.8 中每条「丢失句」去空白后作为子串在候选同 article_id 正文里查找；再比对金标正文字符数与金标答案词面重合。
「丢失句」若只是 `...` 区间分隔符造成的句子边界变化，或位于未进 Top-10 的金标无关文档，不判为关键证据回退。

## 1. 真实金标正文回退（相对 v4.8，候选退回 v4.7 水平）

| qid | 金标正文 v4.7 / v4.8 / 候选 | 丢失去向举例（v4.8 可见 → 候选不可见） | 判定 |
|---|---:|---|---|
| 0067 | 4299 / 6391 / 4299 | Doc 9dbf43e1: `Go to Payouts in your site's dashboard.`（与金标词面重合 1.00） | 仍缺失：v4.8 的短文扩充红利被候选放弃 |
| 0085 | 1350 / 3529 / 1350 | Doc c260289b: `We'll review your request and match you with Professionals that best suit your needs.` | 仍缺失：v4.8 的扩充红利被候选放弃 |
| 0118 | 1332 / 3783 / 1332 | Doc 50d02c7c: `Scroll down to 2-Step verification.`（重合 1.00）、`Choose a backup verification method (if required).`（0.80） | 仍缺失：步骤句在候选里被裁掉 |
| 0190 | 4193 / 5183 / 4257 | Doc b59b43bd: `Connect user input elements to a dataset with the dataset mode set to` | 仍缺失：候选比 v4.8 少 926 金标字符 |
| 0195 | 5550 / 7533 / 5550 | Doc 7c0a5997: `This includes access to personal information and bank details.`（重合 1.00） | 仍缺失：这正是 v4.8 取消降权要修的题，恢复降权后回退 |

## 2. 文本 moved/改写但金标正文量未变（非关键证据回退）

| qid | 金标正文 v4.7 / v4.8 / 候选 | 丢失句最高金标词面重合 | 判定 |
|---|---:|---:|---|
| 0095 | 2973 / 2973 / 2973 | 0.50 | 保留：金标段未缩短，变化在非金标段/句子边界 |
| 0114 | 2541 / 2541 / 2541 | 0.23 | 保留：同上 |
| 0127 | 0 / 0 / 0 | 1.00（但金标未进 Top-10） | 保留：金标不在池内，文字变化不改变金标可见性 |
| 0130 | 4457 / 4457 / 4457 | 0.29 | 保留：同上 |
| 0152 | 1854 / 1854 / 1854 | 0.42 | 保留：同上 |
| 0183 | 0 / 0 / 0 | 0.38（金标未进 Top-10） | 保留：同上 |
| 0199 | 1432 / 1432 / 1432 | 0.17 | 保留：同上 |

## 3. 三道定向题的最终判定

| qid | 证据 | v4.7 | v4.8 | 候选 | 判定 |
|---|---|---|---|---|---|
| 0031 | 金标 Doc1 的 7 个状态词 | rank1 / 3408c，只在其他文档命中 Lost/Disputed/Action needed/Won | rank1 / 3719c，7/7 | rank1 / 3719c，7/7 | **保留**：锚点装配不被降权破坏；逐字片段见 `evidence_snippets.md` |
| 0023 | `contact Wix Customer Care` | rank1 / 5966c，Doc1 可见 | rank1 / 5465c，Doc1 不可见（仅 Doc8/10 泛化句） | rank1 / 6043c，Doc1 可见 | **恢复**：候选金标正文 6043c，高于 v4.7 的 5966c；排名回到 v4.7 的 Doc1/3/7/9 |
| 0180 | `Read or Read & Write mode` 权限限制 | rank1 / 4036c，整句可见 | rank1 / 4107c，仅剩 `... & Write mode.` | rank1 / 4107c，同 v4.8 | **仍缺失**：金标 3e67c735 未进 Top-10；恢复降权不改变 Top-10 集合，也不修复区间拼接把 `Read or Read` 吃掉的问题 |

## 4. 预算

三版均为 body ≤ 20,000、effective ≤ 22,000，超限 0 题：
v4.7 max 19,998 / 21,473；v4.8 max 20,000 / 21,476；候选 max 20,000 / 21,476（见 `offline_compare.md` 第 0 节，从实际 items/text 现算）。
