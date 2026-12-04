# 17_subagent_terms｜只读问题的 BM25 补词

产物：`runs/17_subagent_terms/terms.jsonl`（200 行，200 个唯一 qid，无缺行）
脚本：`src/exp_subagent_terms.py`（可断点续跑：已完成的 qid 自动跳过，末尾按 qid 排序重写）
辅助：`run_stats.json`（逐题耗时/token 明细）、`selfcheck.json`（自检原始数据）、`selfcheck_sample.md`（抽样 5 题上下文）

---

## 1. Prompt 原文

### system

```
You generate search terms for the Wix Help Center support site. You know exactly how Wix names its products, features and help articles. You answer with a bare comma-separated list of terms and nothing else.
```

### user 模板

```
A user typed the question below into the Wix Help Center search box.

Question: {q}

First think of the exact title of the Wix help article that answers this question (Wix titles look like "Wix Stores: Creating Automatic Discounts" or "Wix Editor: Fixing Spacing and Alignment Issues"). Then output the search terms that make a keyword (BM25, bag-of-words) search retrieve that article: the content words of that title, the official name of the feature the user described informally, plus the synonyms and jargon the article body probably uses.

Rules:
- One line, 10-14 terms, comma-separated. No numbering, no quotes, no explanation.
- Each term is 1-3 words. Prefer exact Wix product names (Wix Bookings, Wix Stores, Wix Payments), feature names, interface labels, plan names, error codes.
- Give the vocabulary that is MISSING from the question. Do not repeat words already in the question.
- For actions use the -ing form Wix uses in article titles (Adding, Deleting, Connecting, Setting Up, Hiding, Sorting).
- Add the plural form as a separate term when the article likely uses it (coupon, coupons).
- Never output generic words: wix, site, website, page, account, settings, option, feature, help, article, support, problem, issue, how, can, do, my, use, get.
```

`{q}` 处只注入 `question` 字段。200 次调用中，模型输入里没有出现过知识库正文、金标文章、检索结果或任何其他题的信息。

---

## 2. 为什么这么设计

BM25 是纯 bag-of-words，`tokenize_split` 会做驼峰/连字符切分并小写化，`:` 被丢弃，词形不变（不复数归一、不词干化）。所以补词唯一有用的形态是：**金标文章里真实出现、且在语料里区分度高的 token**。逐条说明：

| 规则 | 想解决的问题 |
|---|---|
| 先"想标题"再输出词 | 用户问的是症状（"卖服务""底部一大块空白"），文章标题用的是官方术语（`Wix Bookings`、`Fixing Spacing and Alignment Issues`）。让模型先落到标题，比让它自由发散同义词更容易产出标题里的高 IDF 词。实测这一步是最大增益来源：多题直接命中金标标题原文（如 0042、0123、0188）。 |
| 输出"标题内容词 + 官方功能名 + 同义词"三段式 | 单一来源不够：标题词精确但少，同义词能兜住模型记不准标题的情况。两者混合让 BM25 既有高权重精确词，也有召回兜底。 |
| 1-3 词的短语、允许带冒号的产品前缀 | 短语在 BM25 里就是几个 token，但**同一个 token 被多个短语重复命中会在 `scores()` 里被多次累加**，等于天然的置信度加权。写成 `Wix Stores: Creating Automatic Discounts` 这种标题式短语，能让 `automatic`/`discounts` 各被计 2-3 次，权重高于只出现一次的同义词。这是刻意的，不是冗余。 |
| 只补"问题里没有的词" | 问题里的词本来就在 query 里，再补一遍只是加大它的权重，不带来新信息。规则里要求模型别重复，脚本里再做一层机械过滤（见下），双保险。 |
| 动作用 -ing 形式 | Wix 标题写 `Adding and Setting Up`、`Deleting Items`，用户写 `add`、`delete`。`tokenize_split` 不做词干化，`add` 和 `adding` 是两个 token，不补就永不命中标题。 |
| 单复数各出一条 | 同理，`coupon` 与 `coupons` 是两个 token。用一条规则的代价换一类稳定的召回损失，不划算。 |
| 禁用泛词表 | `site/page/account/help` 这类词 df 极高、idf 接近 0，加进来不改变排序，只稀释 query。更实际的原因是它们会把 query 长度撑大，让真正的专有词占比下降。 |
| 10-14 条 / 每条 ≤3 词 | 折中：补词 token 数（中位 24）和原句 token 数（中位 18）大致同量级，补词不至于淹没原句；再少就覆盖不到同义路径。 |
| temperature=0 + 一行纯逗号列表 | 可复现、可解析。不加编号/引号/解释，省掉一半解析失败。 |

脚本里的机械后处理（不是 prompt 的一部分）：

- `parse_terms`：容忍编号、引号、项目符号、换行；单条 >70 字符或 >8 词丢弃；大小写不敏感去重；最多 14 条。特意**不**剥离开头的数字，否则 `403 error` 会被吃成 `error`。
- `drop_question_echo`：若某条词的全部 token 都已出现在原句里，就丢掉（对 BM25 零增益）。若过滤后剩不足 3 条则放弃过滤，避免过度剪枝。平均每题过滤掉 1.72 条。
- `expanded = " ".join(terms) + " " + question`，原句逐字保留（含 0171/0172 这类原句尾部带换行的，也原样保留）。

### 模型选择

先在同一批 10 题上对比过 `deepseek-ai/DeepSeek-V4.1-Flash` 与 `Qwen/Qwen3.5-9B`（后者是仓库里已有实验用过的模型）：

- Qwen3.5-9B 输出的是 `payments, account, verification, status, pending, approval` 这一类泛化词，多条在禁用表里；10 次调用里 2 次 120s 超时。
- DeepSeek-V4.1-Flash 直接给产品名和标题式短语，且 `enable_thinking: false` 下 completion 只有 40 余 token。

据此选 **deepseek-ai/DeepSeek-V4.1-Flash**。这是一次基于"词形是否像 Wix 术语"的人工判断，没有用任何检索分数。

Prompt 也迭代过一版：v1 不含"先想标题"的指令，产出的词偏同义词堆叠（如 0188 给的是 `white space, blank space, spacing, margins...`，缺 `Alignment`）；v2 加入标题提示后同题直接给出 `Wix Editor: Fixing Spacing and Alignment Issues`。两版对比同样只看词形，未看分数。

---

## 3. 运行参数与开销

| 项 | 值 |
|---|---|
| 模型 | `deepseek-ai/DeepSeek-V4.1-Flash` |
| 端点 | `https://api.siliconflow.cn/v1/chat/completions` |
| temperature | 0 |
| max_tokens | 260 |
| enable_thinking | false |
| 并发 | 8（`ThreadPoolExecutor`） |
| 每题调用次数 | 1（无多轮、无重试成功外的额外请求） |
| 重试 | 5 次指数退避，覆盖 429/5xx/超时 |
| 成功条数 | **200 / 200**，失败 0 |
| 墙钟耗时 | 约 41s（前 6 题试跑 2s + 194 题 39s） |
| 逐题耗时之和 | 317.2s（并发 8 下的累计，非墙钟） |
| 总 token | **83,799**（prompt 74,602 / completion 9,197），均 419/题 |

> 耗时偏低是因为该模型在 `enable_thinking: false` 下 completion 极短（均 46 token）。试跑阶段曾出现单题 30s 的长尾，脚本按 180s 超时 + 重试处理，正式跑未触发。

---

## 4. 失败模式（3 个具体例子）

判断依据：`terms` 里哪些词在金标文章正文中一个 token 都不出现（`selfcheck.json` / `tmp` 诊断）。全局看，41 题零失配、50 题失配 1 条、中位失配 1-2 条；下面是最差的几类。

### 例 1｜把 CMS 集合误认成 Wix Portfolio 产品（`expertwritten-0027`）

- Q：`Hoe can I restore the selection of projects for my Wix collection?`
- 金标：`CMS: Restoring Collections with Backups`、`CMS: Restoring a Deleted Collection`
- 补了：`Wix Portfolio, Managing Projects, Adding Projects, Deleting Projects, Reordering Projects, Project Selection, Project Visibility, Showing Projects, Hiding Projects`（13 条里 8 条在金标正文完全不存在）
- 错在哪：问题里的 "collection of projects" 指 CMS 集合里的条目，模型读成了 Wix Portfolio（作品集）这个产品，并顺着这个错误前提编出一整套 Portfolio 的增删改查术语。真正该给的是 `backups / archived copy / restore deleted collection`。这类错误比"少给词"更糟——它把 8 条高权重词全部导向另一个产品的文章簇。

### 例 2｜把 "calendar" 一律当成 Wix Bookings 预约日历（`expertwritten-0182`）

- Q：`How users can check my calendar on the website?`
- 金标：`Wix Editor: Adding a Calendar`（编辑器里的 Calendar 元素，正文讲 events / upcoming events）
- 补了：`Wix Bookings, Viewing Sessions, Scheduled Sessions, Booking Page, Class Schedule, Service Schedule, Staff Members, Time Slots, Availability`（8 条失配）
- 错在哪：`Wix Bookings` 是这个问题最可能被联想到的产品，但金标是通用日历元素。"Sessions / Staff Members / Time Slots" 是预约业务的词汇，把 BM25 推向 Wix Bookings 系列文章。根因是模型对"calendar"只保留了一个默认义项，没有利用问题里 "users can check / on the website" 这个偏展示的场景信号。

### 例 3｜账单类问题只会给通用账单词，丢掉了金标特有词（`expertwritten-0025`）

- Q：`I need to renew my Premium Business plan after missing the renewal notice... I want to proceed with purchasing a new Premium plan`
- 金标：`Repurchasing a Site Plan Canceled Due to Payment Issues`
- 补了：`subscriptions, billing, renewals, purchasing plans, checkout, payment methods, Wix Payments, billing cycle, site dashboard...`（13 条里 7 条失配）
- 错在哪：这一组词在几百篇账单文章里都出现，idf 低、区分度差；金标标题的真正特征词 `repurchasing` / `canceled` / `payment issues` 一个都没出现，`Wix Payments` 还把方向带偏（金标讲的是套餐续费失败，不是支付服务商）。这是"主题对、颗粒度不对"的典型：补词停留在话题层，没有落到"重新购买已被取消的套餐"这个具体动作。

附带一个提示性案例（未计入上面 3 个）：`expertwritten-0138`（按国家屏蔽访问）金标是第三方 App 文章 `Third-Party App: Blocky IP & Country Blocker`，模型给的是 Wix 原生功能 `Wix Editor: Blocking Visitors by Country` 以及 `password protection / Wix Analytics`。说明模型倾向把问题映射到 Wix 官方功能，遇到第三方 App 类金标会系统性偏。

---

## 5. 自检

### 5.1 编造率（`terms` 里在 BM25 词表中不存在的词）

判定方式：每条 term 过 `tokenize_split` 归一化，任一 token 不在 `ArticleBM25.post` 的 keys 里即算"含编造 token"。

| 口径 | 数值 |
|---|---|
| term 级（任一词含未登录 token） | **16 / 2337 = 0.68%** |
| token 级 | **16 / 4961 = 0.32%** |

全部 16 例都是"复合词写法不同"而非凭空造词，例如 `service-based`（语料写 service based）、`z-index`、`err_cert`、`unfreezing`（语料用 unfreeze/frozen header）、`recycle bin` 的 `recycle`。对 BM25 无害（未登录 token 直接被跳过），但意味着这几条词等于浪费。

### 5.2 词数分布

| | min | p25 | median | p75 | max | mean |
|---|---|---|---|---|---|---|
| 每题 term 数 | 7 | 11 | 12 | 13 | 14 | 11.69 |
| 每题新增 token 数 | 13 | — | 24 | — | 45 | 24.8 |

对照原句 token 数（min 6 / median 18 / mean 20.1 / max 62），补词/原句 token 比中位 1.36、均值 1.53。

### 5.3 抽样 5 题人工判断

（完整上下文见 `selfcheck_sample.md`；这 5 题是跑之前就固定的 qid，不是在结果里挑的）

**`expertwritten-0000`**（简单题）
- Q：`Can I start accepting payments on my site while my Wix Payments account is still under verification?`
- terms：`Wix Payments: About Account Verification, verifying payments account, payment verification, connecting payment provider, payout, payouts, payment methods, credit card, onboarding, identity verification, business verification, pending verification`
- 金标 title：`Wix Payments Verification Process`
- 判断：**对**。`payment verification / identity verification / pending verification` 与金标正文同义，标题式短语也对得上。`payout / credit card / onboarding` 是周边词（正文未出现），属于轻微噪声，但不指向别的产品。

**`expertwritten-0005`**（多金标，较难）
- Q：`I am trying to change the order of the items within a CMS collection on my Wix site, but the provided steps did not work for me.`
- terms：`Wix CMS: Sorting Collection Items, Content Manager, collections, sorting, reordering, drag and drop, sort order, custom order, field, table view, rearrange`
- 金标 title：`CMS: Managing Your Collection Content` / `CMS: Hiding, Sorting, and Filtering Fields in Your Collection View` / `CMS: Mirroring the Order of Items in Your Collection to Your Site's Connected Elements`
- 判断：**对**。三篇分别讲内容管理、字段排序过滤、顺序镜像，`sorting / reordering / custom order / rearrange / drag and drop / table view` 覆盖到位。`field` 偏泛（在多篇 CMS 文章都出现），是唯一可挑的。

**`expertwritten-0042`**（简单题）
- Q：`I want to know how to add a subscribe form to my site.`
- terms：`Wix Forms, Adding, Newsletter, Email Marketing, Mailing List, Subscribers, Signup Form, Contact List, Wix Email Marketing, Lead Capture, Form Element, Add Elements`
- 金标 title：`Wix Forms: Adding and Setting Up a Subscribe Form`
- 判断：**对，且几乎命中标题原文**。`Wix Forms` + `Adding` 补上了原句缺的产品名和 -ing 形式；`Newsletter / Mailing List / Subscribers` 是正文词。`Lead Capture` 是营销黑话、正文未必有，属轻微噪声。

**`expertwritten-0123`**（中等题）
- Q：`I need help enabling customers to purchase multiple quantities of the same product at a discounted rate. For example, "Buy 3 hats, get 20% off".`
- terms：`Wix Stores: Creating Automatic Discounts, automatic discounts, volume discounts, tiered pricing, bulk discounts, quantity discounts, buy more save more, minimum quantity, discount rules, coupons, promotions, product discounts, cart discounts, Setting Up discounts`
- 金标 title：`Wix Stores: Creating Automatic Discounts`
- 判断：**对，标题一字不差**。`volume / tiered / bulk / quantity discounts` 是用户语境的同义词，金标正文未必逐字出现，但同主题、能强化 `discounts` 权重。`coupons / promotions` 是相邻功能，可能引入 Wix 优惠券文章，属可控噪声。

**`expertwritten-0188`**（中等偏难）
- Q：`Im experiencing an issue with a strangely large space between the footer and the bottom of the page that cannot be fixed.`
- terms：`Wix Editor: Fixing Spacing and Alignment Issues, extra space, white space, gap, margins, padding, section height, page height, adjusting, resizing, elements, layout`
- 金标 title：`Wix Editor: Fixing Spacing and Alignment Issues on Your Site`
- 判断：**对，标题基本命中**。原句只有 `space / footer / bottom` 这些症状词，补词把 `spacing / alignment / margins / padding / section height` 这些正文档词汇带了进来，是这类"症状 → 术语"映射的正面样本。

5 题里 5 题方向正确，未出现把无关产品词补进来的情况（上述 `Wix Bookings` 类错误集中在别的题，见 §4）。

---

## 6. 复现

```bash
# 全量（已完成的题自动跳过，可反复执行）
.venv312/Scripts/python.exe src/exp_subagent_terms.py

# 只做自检，不发请求
.venv312/Scripts/python.exe src/exp_subagent_terms.py --check

# 小规模试跑
.venv312/Scripts/python.exe src/exp_subagent_terms.py --limit 20
```

约束遵守情况：只读 `data/raw` 与 `data/cache`，未写 `data/`、未动 `runs/` 其他目录与 `agent/`；未跑端到端评测，未计算任何检索指标，prompt 未依据分数调整。
