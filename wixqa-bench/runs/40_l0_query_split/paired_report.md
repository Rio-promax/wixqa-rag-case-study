# R40 · 原问检索 vs 条件触发问题拆分（L0 配对报告）

> 数字由 `r40_report.py` 从 `ab_results.json` 现算；规则见同目录 `NOTE.md`。
> 题集 probe60 + probe60_v2，各 60，交集 0；剩余 80 题未参与。
> 所有列均为离线 Top-10 检索与 13K 装配正文；无付费 API 调用。

## 1. 冻结规则与可运行范围

- A 臂：冻结 v4.4 原问检索；B 臂：原问结果始终保留，只在 T1 显式并列任务或 T2 首轮弱检索信号触发时追加子问题检索（≤2 条）。
- 子问题只用冻结父片 BM25 + 已缓存补词；排序分数仍用原问 Qwen3-Reranker-8B 缓存分。原 Top-8 冻结，最多替换第 9/10 槽。
- **范围限制**：子问题 dense 向量与子问题 rerank 分在本地缺失，本轮不调用付费 API。因此 B 只在原 100 候选池内做词法补召回/位次融合；不能评估原池外新文档的召回。

## 2. 基线与总览

| 批次 | A 全命中 | B 全命中 | 净变化 | A retrieval_recall | B retrieval_recall | Δrecall | A 正文金标篇次 | B 正文金标篇次 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| p60 | 52/60 | 52/60 | +0 | 0.9028 | 0.9028 | +0.0000 | 71 | 71 |
| p60v2 | 52/60 | 52/60 | +0 | 0.8917 | 0.9000 | +0.0083 | 68 | 69 |
| 合计 | 104/120 | 104/120 | +0 | 0.8972 | 0.9014 | +0.0042 | 139 | 140 |

历史 104/120 全命中已由同配置重建复现：逐题命中状态与两批 run/ctx 一致 120/120。Δrecall 合计 +0.0042 表示净救回约 0.5 个金标篇次。

### 配对 95% bootstrap CI（5,000 次，seed=0）

| 范围 | Δall_hit 均值 | 95% CI | Δrecall | 95% CI |
|---|---:|---|---:|---|
| p60 | +0.0000 | [+0.0000, +0.0000] | +0.0000 | [+0.0000, +0.0000] |
| p60v2 | +0.0000 | [+0.0000, +0.0000] | +0.0083 | [+0.0000, +0.0250] |
| 合计 | +0.0000 | [+0.0000, +0.0000] | +0.0042 | [+0.0000, +0.0125] |

## 3. 分组：原未全命中 vs 原全命中

| 组 | n | A all_hit | B all_hit | 救回 | 回退 | A recall | B recall | 正文金标篇次 A→B | 代理词覆盖 A→B |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 原未全命中 | 16 | 0 | 0 | 0 | 0 | 0.2292 | 0.2604 | 8→9 | 622→623 |
| 原全命中 | 104 | 104 | 104 | 0 | 0 | 1.0000 | 1.0000 | 131→131 | 4534→4534 |

口径：`all_hit=0` 含完全零召回与部分命中；状态翻转只统计 zero/partial/all 三类之间的变化。

## 4. 状态翻转题（zero/partial/all）

| qid | 批次 | A→B | 触发原因 | 新增文档 | 退出文档 | 正文金标篇次 | 代理词覆盖 |
|---|---|---|---|---|---|---:|---:|
| expertwritten-0081 | p60v2 | zero→partial | T1_list3 | 42a27f80 Wix Payments: Service Fees | 0fa57592 Wix Retail POS: About Wix POS for Your Brick and | 0→1 | 13→15 |

## 5. 所有 Top-10 变化题逐题明细

### expertwritten-0088（p60，partial→partial）

- 问句：I would like to know how to customize the text in automated emails for Wix Bookings (confirmation, cancellation and reminders for users)
- 触发原因：`T1_list3`
- 子问题：I would like to know how to customize the text in automated emails for Wix Bookings (confirmation cancellation; I would like to know how to customize the text in automated emails for Wix Bookings (confirmation reminders for users)
- 新增文档：a89afca4 Wix Bookings Request: Customizing Emails to Clie；原池排名 11 → Top-10 槽 10；bonus=0.03，子问题最好名次=11；进入正文=是；金标=否
- 退出文档：7cc18555 Wix Stores: Managing Emails Sent to Customers；原池排名 10，原槽 10；原正文=是，B 正文=否；金标=否
- 正文证据：金标篇次 1→1，代理词覆盖 51→50，字符 12904→12212；池外无 rerank 阻断 0 条。

### expertwritten-0110（p60，all→all）

- 问句：The picture on my mobile site is dark. Its a standalone image that was carried over from my desktop site. I need guidance on adjusting the image settings for my mobile site.
- 触发原因：`T2_n_docs=8`
- 子问题：guidance The picture on my mobile site is dark. Its a standalone image that was carried over from my desktop site. I need guidance on adjusting the image settings for my mobile site.; dark The picture on my mobile site is dark. Its a standalone image that was carried over from my desktop site. I need guidance on adjusting the image settings for my mobile site.
- 新增文档：4a6bf0a5 Wix Stores: Adding Images, GIFs, and Videos to P；原池排名 11 → Top-10 槽 10；bonus=0.03，子问题最好名次=15；进入正文=否；金标=否
- 退出文档：d4735d86 Email Marketing: Editing a Campaign Image in the；原池排名 10，原槽 10；原正文=否，B 正文=否；金标=否
- 正文证据：金标篇次 1→1，代理词覆盖 54→54，字符 12871→12871；池外无 rerank 阻断 0 条。

### expertwritten-0149（p60，zero→zero）

- 问句：Im experiencing an issue with my image on the website. When I try to resize it, the image gets cut off and then multiplies.
- 触发原因：`T1_list3`
- 子问题：Im experiencing an issue with my image on the website. When I try to resize it the image gets cut off; Im experiencing an issue with my image on the website. When I try to resize it then multiplies
- 新增文档：c4f7fc12 Using the Wix Image Resizer；原池排名 11 → Top-10 槽 10；bonus=0.06，子问题最好名次=1；进入正文=是；金标=否
- 退出文档：d489ff1a Wix Blog: Adding and Setting Up a Post List；原池排名 10，原槽 10；原正文=是，B 正文=否；金标=否
- 正文证据：金标篇次 0→0，代理词覆盖 20→20，字符 8196→8040；池外无 rerank 阻断 0 条。

### expertwritten-0196（p60，all→all）

- 问句：Im having trouble resizing the image and adding text to a new section I added to my site on Wix editor.
- 触发原因：`T2_fold_floor`
- 子问题：resizing Im having trouble resizing the image and adding text to a new section I added to my site on Wix editor.; trouble Im having trouble resizing the image and adding text to a new section I added to my site on Wix editor.
- 新增文档：d489ff1a Wix Blog: Adding and Setting Up a Post List；原池排名 16 → Top-10 槽 10；bonus=0.03，子问题最好名次=9；进入正文=是；金标=否
- 退出文档：16e49cc8 Wix Editor: Adding and Customizing Text Masks；原池排名 19，原槽 10；原正文=是，B 正文=否；金标=否
- 正文证据：金标篇次 1→1，代理词覆盖 22→22，字符 12039→12863；池外无 rerank 阻断 5 条。

### expertwritten-0078（p60v2，all→all）

- 问句：Im having trouble with my site not being indexed by Google. Ive checked that my site is published and not password protected, but its still not being indexed.
- 触发原因：`T2_fold_floor`
- 子问题：indexed Im having trouble with my site not being indexed by Google. Ive checked that my site is published and not password protected, but its still not being indexed.; checked Im having trouble with my site not being indexed by Google. Ive checked that my site is published and not password protected, but its still not being indexed.
- 新增文档：056aad78 Preventing Search Engines from Indexing Your Sit；原池排名 16 → Top-10 槽 10；bonus=0.06，子问题最好名次=3；进入正文=是；金标=否
- 退出文档：2720d1fa Removing Pages that Incorrectly Appear in Google；原池排名 13，原槽 10；原正文=是，B 正文=否；金标=否
- 正文证据：金标篇次 1→1，代理词覆盖 64→64，字符 12415→12460；池外无 rerank 阻断 0 条。

### expertwritten-0081（p60v2，zero→partial）

- 问句：How do the payment processing fees for credit card, PayPal, and Apple Pay work in Canada?
- 触发原因：`T1_list3`
- 子问题：How do the payment processing fees for credit card PayPal; How do the payment processing fees for credit card Apple Pay work in Canada
- 新增文档：42a27f80 Wix Payments: Service Fees；原池排名 13 → Top-10 槽 10；bonus=0.06，子问题最好名次=2；进入正文=是；金标=是
- 退出文档：0fa57592 Wix Retail POS: About Wix POS for Your Brick and；原池排名 10，原槽 10；原正文=是，B 正文=否；金标=否
- 正文证据：金标篇次 0→1，代理词覆盖 13→15，字符 8204→8795；池外无 rerank 阻断 1 条。

### expertwritten-0144（p60v2，all→all）

- 问句：I'm trying to copy a gallery page with pictures from one Wix site to another using the Wix Editor. The paste option appears, but the images do not transfer, and I do not get an option to upload the images.
- 触发原因：`T1_list3`
- 子问题：I'm trying to copy a gallery page with pictures from one Wix site to another using the Wix Editor. The paste option appears but the images do not transfer; I'm trying to copy a gallery page with pictures from one Wix site to another using the Wix Editor. The paste option appears I do not get an option to upload the images
- 新增文档：4ccafdc0 Wix Media: Uploading Media Inside Your Editor；原池排名 11 → Top-10 槽 10；bonus=0.03，子问题最好名次=6；进入正文=是；金标=否
- 退出文档：d4e0c55a Wix Editor: Adding and Managing Gallery Images；原池排名 10，原槽 10；原正文=是，B 正文=否；金标=否
- 正文证据：金标篇次 1→1，代理词覆盖 20→20，字符 11979→12075；池外无 rerank 阻断 0 条。

### expertwritten-0183（p60v2，zero→zero）

- 问句：I want to know how to set up a table and connect it to my collection in Wix Studio.
- 触发原因：`T1_two_actions`
- 子问题：I want to know how to set up a table; connect it to my collection in Wix Studio.
- 新增文档：f86ab28b CMS: Adding and Setting Up a Single Item Collect；原池排名 16 → Top-10 槽 10；bonus=0.03，子问题最好名次=11；进入正文=是；金标=否
- 退出文档：2e3a22ed CMS: Displaying Your Wix Stores Categories on An；原池排名 10，原槽 10；原正文=是，B 正文=否；金标=否
- 正文证据：金标篇次 0→0，代理词覆盖 45→45，字符 12917→12874；池外无 rerank 阻断 0 条。

### expertwritten-0199（p60v2，all→all）

- 问句：Im trying to remove a menu from the header of my Wix site.
- 触发原因：`T2_fold_floor`
- 子问题：header Im trying to remove a menu from the header of my Wix site.; remove Im trying to remove a menu from the header of my Wix site.
- 新增文档：74503826 Wix Editor: Hiding the Header and Footer on a Sp；原池排名 19 → Top-10 槽 10；bonus=0.06，子问题最好名次=4；进入正文=是；金标=否
- 退出文档：06cc1583 Site Members: Adding and Managing Private Member；原池排名 17，原槽 10；原正文=是，B 正文=否；金标=否
- 正文证据：金标篇次 1→1，代理词覆盖 15→15，字符 12015→12622；池外无 rerank 阻断 0 条。

## 6. 新增文档但正文没新增可用证据

- expertwritten-0088（p60）：新增 1 篇、退出 1 篇；金标篇次 1→1，代理词 51→50
- expertwritten-0110（p60）：新增 1 篇、退出 1 篇；金标篇次 1→1，代理词 54→54
- expertwritten-0149（p60）：新增 1 篇、退出 1 篇；金标篇次 0→0，代理词 20→20
- expertwritten-0196（p60）：新增 1 篇、退出 1 篇；金标篇次 1→1，代理词 22→22
- expertwritten-0078（p60v2）：新增 1 篇、退出 1 篇；金标篇次 1→1，代理词 64→64
- expertwritten-0144（p60v2）：新增 1 篇、退出 1 篇；金标篇次 1→1，代理词 20→20
- expertwritten-0183（p60v2）：新增 1 篇、退出 1 篇；金标篇次 0→0，代理词 45→45
- expertwritten-0199（p60v2）：新增 1 篇、退出 1 篇；金标篇次 1→1，代理词 15→15

原可用金标证据被挤出正文的题数：**0**。

## 7. 成本

- p60：触发 5/60，子问题检索 10 次，Top-10 净增换 4 篇（槽位替换 6 次），池外无 rerank 阻断 5 条，本地耗时 11.27s，付费 API 调用 0。
- p60v2：触发 9/60，子问题检索 18 次，Top-10 净增换 5 篇（槽位替换 9 次），池外无 rerank 阻断 1 条，本地耗时 10.07s，付费 API 调用 0。
- 全脚本（含缓存加载）耗时 32.09s；付费 API 调用 0。

## 8. 判定（按 NOTE 冻结的最小升级条件）

1. 120 题 all_hit 净增 ≥2 题？**否（0）**。
2. 原未全命中组净救回 ≥2 题且原全命中组回退 0？**否（救回 0，回退 0）**。
3. 至少一半净救回题正文新增证据？无可计入的 all_hit 救回题；只有 0081 从 zero→partial 且正文新增 1 篇金标（代理词 +2）。
4. 原关键证据被挤出正文 0 题？**是**。

**结论：暂缓进 L1；本轮离线证据不足以支持问题拆分作为下一轮改动。** 唯一正向信号是 `probe60_v2` 的 `0081`（并列支付方式题）零召回→部分命中，且新增金标文章进入正文；但它不改变 all_hit，且 Δrecall 95% CI 跨 0。若要继续，应先补齐子问题 dense/rerank 的离线可用工件，再在同样冻结规则下重跑，或把并列项拆分只用于显式列表题做定向 L1。

