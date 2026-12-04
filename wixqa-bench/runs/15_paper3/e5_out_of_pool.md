# 池外 16 条：逐条对比

> 数据：`e5_out_of_pool.json`（原始 dump 在 `e5_dump.md`）。
> 题：expertwritten 前 200；这里的 16 条 = 缺失金标中，向量 top-100 块与 BM25 top-100 块都不包含的那部分。

## 先明确两个词

- **池**：送进重排的候选集，不是整个库。当前是「向量 top-100 块 ∪ BM25 top-100 块」。
- **池内**：金标文章至少有 1 个块在这 200 个块里。重排的输入里有它，就有机会被抬进前 10。
- **池外**：两个检索器的前 100 都没有它的任何块。重排再强也看不到——这是纯召回缺口。

## 三个层次，别混

| 名称 | 是什么 | 来源 |
|---|---|---|
| **参考答案**（本文里的“答”） | 专家手写的分步答案，用来判 Factuality / Context Recall | 数据集 `answer` 字段，**不是我们系统的输出** |
| **金标文章** | 参考答案所依据的 KB 文章 id 列表 | 数据集 `article_ids` 字段 |
| **文章角色** | 这篇文章在答案里是主答案、前置步骤，还是顺带引用 | 本文人工判断，数据集没有这个标注 |

关键：`article_ids` 记的是“参考答案用到了哪些文章”，**不是**“必须检索到才能答对”。所以当一篇文章只被顺带引用时，它在检索指标里就成了噪声——这就是 C 类的来源。

## 总账

| 类型 | 条数 | 特征 | 能否修 |
|---|---:|---|---|
| A 近失 / 补词可救 | 7 | 向量名次 101–300，或补词后 BM25 进前 100 | 能，加深池或换词法臂 |
| B 流程 / 语义缺口 | 3 | 问题描述症状，金标是前置步骤或泛化说明页 | 单轮检索难，要拆题或多跳 |
| C 疑似金标是次要引用 | 6 | 问题与文章讲的不是一件事 | 不该修检索，该审标注 |

分类按**主因**：个别条目同时具备两种特征，例如 0066（向量 276，算近失；但金标是产品总览页，归 B）。

---

## 三个代表案例：问什么、答什么、为什么没中

### 例 1｜A 类（词表缺口）：0003

- **问题**：`I want to know if the Wix store function work for selling services instead of just physical goods`
- **答案**：`Wix Stores gives you all the tools you need to create a sleek, professional online store... Wix Bookings, however, is an easy-to-use scheduling system that lets your members book and pay for services online...`
- **金标**：`Wix Bookings: About Wix Bookings`（5,801 字）
- **角色**：主答案——但只对应问题里“卖服务”那一半；另一半（Stores）另有文章。
- **向量为什么没中**：query 的实词是 store、physical goods、function；Bookings 那篇的实词是 scheduling、book、services、workshops。唯一共享的是 services，而 “Wix store” 把整句向量拉向 Stores 系列——top5 全是 `Wix Stores: ...`。dense 衡量的是“整体在讲什么”，query 的主语就是 store，所以它忠实地选了 store。
- **BM25 为什么没中**：字面匹配。文章通篇没有 “store function”“physical goods”；services 的 IDF 很低，撑不起排序，排到 1386。
- **补词为什么能救**：模型写出 `Wix Bookings / scheduling / appointments / booking system`，BM25 排到 16；但向量侧完全没有它，RRF 融合后掉到 42。

### 例 2｜B 类（流程缺口）：0028

- **问题**：`How can I set up an automation for a clients birthday to send an email offering a free class?`
- **答案**：`To do this, you first need to create a contacts segment that groups contacts by birthday. To create a segment: Go to Contacts... Click the Segments tab...`
- **金标**：`Wix Contacts: Creating a Segment`（7,262 字）
- **角色**：前置步骤——答案的第一步，不是全部答案。
- **向量为什么没中**：query 的语义中心是“生日 + 自动化 + 免费课邮件”，文章讲的是“联系人分组”这个前置动作。语义距离远，query 里也没有 segment / contacts，排到 948。
- **BM25 为什么没中**：query 里有 birthday，但文章是通用分组文，birthday 只是举例；真正决定命中率的 segment 在 query 里根本没出现，排到 247。
- **补词为什么也救不了**：9B 模型不知道「Wix 的生日自动化必须先建 segment」——这是产品流程知识，不是词表知识，补出来的是 automation / email / campaign，排到 373。
- **结论**：不是检索器不行，是单轮 query 不包含解题链条。

### 例 3｜C 类（标注问题）：0087

- **问题**：`I would like to know how to customize the content in automated emails for Wix Bookings (confirmation, cancellation and reminders for users)`
- **答案**：`To edit the content of automatic emails such as confirmation, cancellation, and reminder emails in Wix Bookings... Go to your site's dashboard and navigate to Booking Settings...`
- **金标**：`Email Marketing: Adding Elements to Your Campaign`（8,747 字）
- **角色**：次要引用——参考答案顺带提到“邮件里能加元素”，但主答案在 Bookings 的邮件通知文档里。
- **为什么两路都没中**：这篇文章讲的是 newsletter / campaign 的排版元素（加图片、加按钮、加订阅框），和“预订确认邮件”只共享 email 一个词。向量 >3000 名、BM25 1843 名。
- **真正的正解**：检索回来的 `Wix Bookings: Managing Your Outbound Client Emails` 才是用户要的。
- **判断**：不是检索失败，是金标把参考答案里顺带引用的文章当成了答案。为它调检索，会伤害真实问题。

---

## A 类：近失或补词可救（7 条）

### 1. expertwritten-0003（金标 2 篇）
- **问题**：Wix 的 store 功能能不能卖服务，而不是只卖实物。
- **金标**：`Wix Bookings: About Wix Bookings`（5,801 字）。名次：vector 542 / bm25 1386 / **bm25_exp 16**。
- **对比**：问题全篇在说 store、goods、physical；文章说的是 scheduling system、book and pay for services、workshops。共享词只有 Wix / services，缺 bookings、scheduling。
- **判断**：典型词表缺口。向量被 “Wix store” 带偏，top5 全是 Stores 系列。
- **修法**：非对称输入（向量用原句、BM25 用补词），这条能捞回。

### 2. expertwritten-0048（金标 2 篇，第 1 篇）
- **问题**：把 premium 上的域名换掉，现有订阅能不能跟着换。
- **金标**：`Domain Structure after Purchasing a Site Plan`（509 字）。名次：vector 530 / bm25 294 / **bm25_exp 100**。
- **对比**：问题说 switch、subscription、closing；文章说 upgraded、eligible、voucher、site plan。缺的是 “site plan” 这个产品词。
- **判断**：金标是一篇 509 字的短说明，词面极窄，靠语义很难赢过那些“域名转移”长文。
- **修法**：补词把 “site plan” 带进来，正好卡在第 100 名；池深加到 150 就进。

### 3. expertwritten-0071（金标 2 篇）
- **问题**：哪个 PayPal 账号连在站上，第二笔钱去哪了。
- **金标**：`Getting an Overview of Your Payments`（3,510 字）。名次：vector 151 / bm25 >3000 / **bm25_exp 79**。
- **对比**：问题说 figuring、went、second account；文章说 overview、transactions、tallying。问题是“查账”的口语说法，文章是后台功能的正式名。
- **判断**：意图对，词面不对。向量差 51 名，补词后 BM25 进前 100。
- **修法**：非对称 RRF / 池深 200。

### 4. expertwritten-0124（金标 2 篇）
- **问题**：重装 blog app 解决加载问题。
- **金标**：`Wix Blog: Deleting Your Blog`（1,215 字）。名次：vector 546 / bm25 375 / **bm25_exp 46**。
- **对比**：问题说 reinstall、loading；文章说 delete、re-adding、restores。重装的第一步是删除，词面上完全不重叠。
- **判断**：流程前置步骤。补词后 BM25 排 46，说明模型写到了 delete/re-add 这类词。
- **修法**：非对称输入直接覆盖。

### 5. expertwritten-0195（金标 2 篇，第 1 篇）
- **问题**：给开发者开权限接 Beam 支付，该给什么权限。
- **金标**：`Wix Payments: Assigning Payments Roles`（3,812 字）。名次：vector 119 / bm25 1916 / **bm25_exp 83**。
- **对比**：问题说 grant、developer、integrate、safety；文章说 co-owner、accountant、payments role。缺的是 “payments role” 这个后台术语。
- **判断**：差 19 名，补词后进前 100。
- **修法**：池深 150 或补词臂。

### 6. expertwritten-0195（金标 2 篇，第 2 篇）
- **问题**：同上。
- **金标**：`Roles & Permissions: Overview`（7,423 字）。名次：vector 204 / bm25 578 / **bm25_exp 48**。
- **对比**：问题说权限，文章说 invite、collaborator、role、access。问题没出现 “roles & permissions” 这个栏目名。
- **判断**：同一条问题的第二篇金标，属于“主答案 + 权限总览”的组合。补词把它拉到 48。
- **修法**：同上。

### 7. expertwritten-0197（金标 1 篇）
- **问题**：菜单项上的文字改不动。
- **金标**：`Wix Editor: Managing Advanced Menus`（4,493 字）。名次：**vector 103** / bm25 169 / bm25_exp 78。
- **对比**：问题说 text、menu item、won't update；文章说 advanced menu、rename、sub-navigation。缺 “advanced menu” 这个限定词。
- **判断**：只差 3 名。而 top1 是 `Changing the Text on a Menu Item`，从答案角度更贴题，金标更像“相关文章”。
- **修法**：池深 150 即进；这条同时有标注争议。

---

## B 类：流程 / 语义缺口（3 条）

### 8. expertwritten-0009（金标 2 篇）
- **问题**：PayPal 连不上，Accept Payments 里没有这个选项，账号和地区都确认过了。
- **金标**：`Troubleshooting Third Party Provider Connection Issues`（2,877 字）。名次：vector 308 / bm25 408 / bm25_exp 164。
- **对比**：问题描述的是症状（option not available），金标是排障总览页。top5 全是具体 PayPal 文章（连接、待处理付款、按钮）。
- **判断**：金标是“总览型”文章，标题里没有 PayPal，词面天然吃亏。
- **修法**：单轮词法很难；要么给“总览/排障”类文章加类型先验，要么接受具体文章也答对。

### 9. expertwritten-0028（金标 3 篇）
- **问题**：客户生日自动发邮件，送一节免费课。
- **金标**：`Wix Contacts: Creating a Segment`（7,262 字）。名次：vector 948 / bm25 247 / bm25_exp 373。
- **对比**：问题说 birthday、automation、free class；金标说 segment、contacts、filter。答案链条是「建联系人分组 → 按生日触发自动化」，金标只是第一环。
- **判断**：多跳。问题里没有任何词指向“分组”，模型也补不出这一步（它不知道 Wix 的自动化要先建 segment）。
- **修法**：拆题（先问“怎么按生日筛联系人”，再问“怎么触发邮件”）或流程知识库；单轮补词无效。

### 10. expertwritten-0066（金标 2 篇）
- **问题**：Wix Payments 报地区或货币错误。
- **金标**：`About Wix Payments`（2,936 字）。名次：vector 276 / bm25 451 / bm25_exp 131。
- **对比**：问题说 region、currency、error；金标是国家/货币支持列表。标题 “About Wix Payments” 太泛，词面打不过 “Connecting X as a Payment Provider”。
- **判断**：意图是“可用性查询”，文章是“产品总览”。补词到 131，仍差一点。
- **修法**：给产品总览页加实体权重（标题命中 Wix Payments 加分），或池深 200。

---

## C 类：疑似金标是次要引用（6 条）

### 11. expertwritten-0048（金标第 2 篇）
- **问题**：换域名，订阅能不能跟着换。
- **金标**：`Assigning a Premium Plan to a Different Site in Your Wix Account`（1,102 字）。名次：vector 184 / bm25 >3000 / bm25_exp 292。
- **对比**：问题问“域名换绑”，文章讲“把套餐从一个站点挪到另一个站点”。只有“新域名 = 新站点”这条隐含路径能把两者连起来。
- **判断**：中等置信的次要引用。参考答案正文讲的是 DNS 连接，不是套餐转移。
- **修法**：不建议为它调检索；若确认是次要引用，标 gold 时降权。

### 12. expertwritten-0087 / 13. expertwritten-0088（两题近乎重复）
- **问题**：自定义 Wix Bookings 的自动邮件（确认、取消、提醒）。
- **金标**：`Email Marketing: Adding Elements to Your Campaign`（8,747 字）。名次：vector >3000 / bm25 1843 / bm25_exp 453（0088 为 538）。
- **对比**：问题说 Bookings、confirmation、cancellation、reminders；文章说 campaign、newsletter、subscribers、elements。两个产品，只有 “email” 一个共享词。
- **判断**：高置信次要引用。检索回来的 `Wix Bookings: Managing Your Outbound Client Emails` 才是正解。
- **修法**：不该修检索；该审这两条金标。

### 14. expertwritten-0120（金标 2 篇）
- **问题**：订单付款已发出后，怎么换支付服务商。
- **金标**：`Setting up Your Payment Method in Wix Hotels`（1,538 字）。名次：vector 752 / bm25 >3000 / bm25_exp 411。
- **对比**：问题没有任何 “hotels” 线索；文章是 Wix Hotels 的支付设置。
- **判断**：高置信次要引用（参考答案举了 Hotels 的例子）。
- **修法**：不修。

### 15. expertwritten-0136（金标第 1 篇）
- **问题**：页面从菜单隐藏，但仍能发链接给别人访问。
- **金标**：`Wix Editor: Preventing Search Engines from Indexing Your Page`（1,408 字）。名次：vector 289 / bm25 2479 / bm25_exp 2623。
- **对比**：问题说 hide、link、people；文章说 indexing、crawled、sitemap。一个是站点内隐藏，一个是搜索引擎不索引。
- **判断**：主题相邻、意图不同。中等置信次要引用。
- **修法**：不修。

### 16. expertwritten-0136（金标第 2 篇）
- **问题**：同上。
- **金标**：`Wix Editor: Managing Your Pages in the Mobile Editor`（1,941 字）。名次：vector 142 / bm25 318 / bm25_exp 547。
- **对比**：文章讲移动端编辑器里隐藏页面；问题是桌面站点隐藏但保留链接。
- **判断**：同一问题的第三篇金标，属于“移动端也要处理”的补充。中等置信次要引用。
- **修法**：不修；若保留，池深 200 可覆盖。

---

## 池外怎么修（按性价比）

| 手段 | 覆盖几条 | 成本 | 已验证效果 |
|---|---:|---|---|
| 池深 100 → 300（只加深，不换模型） | 8（向量名次 101–300） | 重排候选 ×3，API 费线性涨 | 未跑；只保证进候选，不保证进前 10 |
| 非对称输入：向量原句 + BM25 补词 | 6（融合后 25–98 名） | 补词 200 次调用，已跑 | **6 条进融合池，0 条进前 10** |
| 拆题 / 多跳 | 3（B 类） | 每题多次检索 + 生成 | 未跑 |
| 审标注，不修检索 | 6（C 类） | 人工 | 改金标会动历史基线，需版本化 |

**为什么进了池还是进不了前 10**：RRF 对“只在一个列表里出现”的证据打折。0003 的 BM25 名次是 16，融合后排到 42；0071 两路都在前 90，融合后 47；0197 两路 63/78，融合后 25。最强的也只到 25，离前 10 还有距离。

**下一步的门是重排，不是再调权重**：把词法权重调高（1:1.5、1:2）整体反而掉到 0.720 / 0.715，16 条一条没进前 10。重排是唯一还没试的那道门——这 6 条已经在候选里，cross-encoder 有机会把它们抬上去。

**先做哪个**：先处理池内排序（RRF 已验证 +0.02~0.03），再做池外 6 条的“RRF + 重排”，最后才考虑加深池。

## 流程缺口（B 类）怎么解

三条路，按代价排：

1. **拆题（并行）**：LLM 把问题拆成 2–3 个互不依赖的子问题，各检一次，取并集。0028 拆成「按生日给联系人分组」「在分组上触发自动化」「邮件里放免费课」。
2. **多跳（串行）**：第一跳拿到“segment”这个词，第二跳用它去查“segment + birthday + automation”。和拆题的区别是：下一步依赖上一步的产出。
3. **产品流程先验**：把“自动化必须先建 segment”这类规则写成模板或知识，查询时强制补这一步。最准，也最贵，只适合高频流程。

**怎么判断拆得对不对**：不判断“拆法唯一正确”，只判断“并集有没有覆盖答案要点”。0028 的验收标准不是“必须拆成三句”，而是“三句检索回来的并集里，金标 3 篇是否都出现”。拆题是手段，覆盖率是标准。

**代价**：每题 2–3 次检索 + 一次规划调用，延迟翻倍；评测口径要从单次 top-10 改成并集，历史基线不可直接比。

## 拆题凭什么拆成三个

- 我举的三问是**从参考答案反推**的，属于分析，不是可部署的规则。换个人可能拆成两句或四句，都说得通。
- 部署时不能靠“标准答案”，只能靠三种办法：
  1. LLM planner 生成 2–4 个子问题，跑 3 次取并集（自一致性）；
  2. 固定四要素模板：对象（contacts）+ 条件（birthday）+ 动作（send email）+ 位置（automation）；
  3. 迭代式：先检索，若上下文里没有可执行步骤，再生成下一问。
- 评价拆题不看“拆得像不像”，只看“并集覆盖率”和“最终 F”。拆得越多，召回越高、噪声也越多；上限设 3 问。

## 补词是谁补的

- 是 **LLM 补的**（Qwen3.5-9B，temperature 0，prompt 冻结），不是人工词表。
- 它**不看我们的库**，只看问题这一句，靠世界知识猜“写文章的人会用什么词”。
- 猜错的词如果库里不存在，BM25 直接跳过，加 0 分，几乎零成本；危险的是“猜中但指错”——0028 若补出 “Wix Stores”，就会把错文章拉上来。
- 它猜不出的，是产品流程词（segment 与 automation 的先后关系）和冷门套餐名（Business Elite）。这两类要么给词表，要么拆题，补词本身解决不了。

## 四个手段分别指什么

### 非对称输入
同一个问题准备两个版本：**向量用原句**（语义干净，不被额外词稀释），**BM25 用原句 + LLM 补的标识符**（词面更全）。两路各取前 100，再做 RRF。不是“补词对所有检索器都用”，而是按各通道的脾气分别喂。

### 拆题 / 多跳
- **拆题**：把一句复合问题拆成几句互不依赖的子问题，并行检索，结果合并。例如“生日自动发邮件送免费课”可拆成「怎么按生日给联系人分组」「怎么在分组上触发自动邮件」「怎么在邮件里放免费课优惠」。
- **多跳**：后一问依赖前一问的结果，串行。例如先检索到“segment 是分组”，再用“segment + birthday + automation”去查第二步。
- **区别**：拆题是并行、互不依赖；多跳是串行、下一步要用上一步的产出。
- **代价**：每题 2–3 次检索，延迟翻倍；评测口径要从“单次 top-10”改成“多次检索的并集”，历史基线不可直接比。
- **适用**：B 类的 3 条。0028 的答案链条是「建 segment → 设自动化 → 发邮件」，query 只说了头和尾，中间那步用户根本不知道。

### 审标注
把金标拿出来人工确认“它到底是不是这道题的答案”。e5 里 6 条疑似次要引用，例如 0087 的金标是 Email Marketing、0120 的金标是 Wix Hotels、0136 的金标是 SEO 索引——它们出现在参考答案的引用里，但不是问题的主答案。处理方式只有两种：改金标（要版本化、重跑历史基线），或在指标里单列、不纳入优化目标。**不能用检索优化去追它们。**

### 加深池
把送进重排的候选从 100 加到 300。只影响“有没有机会被重排看到”，不保证排得进前 10。代价是重排调用量线性上涨，且长文章、近重复文章更容易占位。e5 里 8 条向量名次在 101–300，是它的目标人群。

## 一句话

16 条池外里，只有 10 条是检索该负责的（A 7 + B 3）；其中 8 条是“差几十名”，不是“找不到”。剩下 6 条是金标把次要引用当成了答案，修检索是在给标注擦屁股。
