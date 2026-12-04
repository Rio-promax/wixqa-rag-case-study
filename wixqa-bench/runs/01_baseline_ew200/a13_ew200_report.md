# WixQA 评测报告 — a13_ew200

- 数据：`out\a13_ew200.jsonl`
- 多文档题占比：0.260（金标 article_ids > 1）
- 配置：k=10，单篇上限 4000 字符，faiss+text-embedding-v3/article，产品名补丁 CloudSync Pro->Wix
- 被测模型：qwen-flash；评审模型：qwen-max（Factuality/Groundedness 各评 3 次取均值）

| 指标 | 全量 | 单文档题 | 多文档题 |
|---|---|---|---|
| 样本数 n | 200 | 148 | 52 |
| Factuality (LLM judge) | 0.816 | 0.823 | 0.795 |
|   ±95% CI | 0.027 | 0.032 | 0.054 |
| Context Recall (LLM judge) | 0.888 | 0.891 | 0.880 |
| Groundedness (补充, 非论文口径) | 0.834 | 0.832 | 0.842 |
| 检索全命中率 (all gold in top-k) | 0.685 | 0.804 | 0.346 |
| 检索召回率 (article level) | 0.757 | 0.804 | 0.622 |
| F1 (token) | 0.405 | 0.401 | 0.419 |
| ROUGE-1 (F 值，n=1 时与 F1 相同) | 0.405 | 0.401 | 0.419 |
| ROUGE-2 | 0.167 | 0.170 | 0.160 |
| BLEU-4 (句级均值) | 0.097 | 0.098 | 0.094 |
| BLEU-4 (语料级) | 0.098 | 0.098 | 0.096 |
| 延迟 p50 (ms) | 3729 | 3645 | 3932 |
| 延迟 p95 (ms) | 6670 | 6670 | 6183 |
| 延迟均值 (ms) | 3913 | 3826 | 4159 |
|   检索 p50 (ms) | 234 | 232 | 243 |
|   生成 p50 (ms) | 3424 | 3374 | 3715 |
| token 均值/题 | 4772 | 4718 | 4926 |
| token 总量 | 954413 | 698266 | 256147 |
| 实际转人工率 | 0.000 | 0.000 | 0.000 |
| 原文升级关键词会命中率 | 0.035 | 0.047 | 0.000 |
| 报错数 | 0 | 0 | 0 |
| 被 max_tokens 截断数 | 0 | 0 | 0 |

## 分层含义

- **单文档题 vs 多文档题**的差距，衡量这个 agent 的多跳能力。agent 13 是线性 retrieve→generate，只有一次检索机会，多文档题是它的结构性短板。
- **Context Recall 高但 Factuality 低** → 检索到了，生成没用上（改 prompt 或换模型）。
- **Context Recall 低** → 检索没找到（改 chunk、k、换 dense）。

## 检索命中 vs 生成质量

| 分组 | n | Factuality | Context Recall | Groundedness |
|---|---|---|---|---|
| 金标文章全部进 top-k | 137 | 0.847 | 0.952 | 0.854 |
| 金标文章未全进 top-k | 63 | 0.746 | 0.749 | 0.792 |

两组差值就是「检索没找到」对最终答案的实际杀伤力。

## Factuality 最低的 5 题

### expertwritten-0027 — factuality=0.00, recall=0.000, grounded=0.500
- Q: Hoe can I restore the selection of projects for my Wix collection?
- 生成: To restore the selection of projects for your Wix collection, follow these steps:

1. Go to your **Wix site’s dashboard**.
2. Click on **Portfolio** in the left-hand menu.
3. Navigate to the **Collections** tab.
4. Find the collection you want to restore and **hover over it**.
5. Click the **More Ac
- 金标: Go to [CMS] (https://www.wix.com/my-account/site-selector/?buttonText=Open%20Content%20Manager&title=Select%20a%20Site&autoSelectOnSingleSite=true&actionUrl=https://www.wix.com/dashboard/%7B%7BmetaSiteId%7D%7D/database/) in your site's dashboard.
  Click More Actions at the top. 
  Click Backups.
  
- judge: n=3; The generated answer does not cover the essential steps for restoring a backup of collections as described in the ground truth, instead it provides instructions for managing and showing projects within a collection.

### expertwritten-0053 — factuality=0.00, recall=1.000, grounded=0.500
- Q: I would like to change my billing cycle from 2 years to monthly payments.
- 生成: Unfortunately, **you cannot change your billing cycle from a 2-year plan to monthly payments**. Once you've purchased a multi-year subscription (2 or 3 years), the billing cycle is fixed and cannot be shortened.

However, here are your options:

- **Keep your current 2-year plan**: You’ll continue e
- 金标: To change your billing cycle to monthly, please follow these instructions:
  Go to [Premium Subscriptions] (https://manage.wix.com/studio/subscriptions?originWidgetName=billings) in your Wix account.
  Click the More Actions icon next to the relevant plan. 
  Click Change Billing Cycle.
  Select you
- judge: n=3; The generated answer contradicts the ground truth by stating that the billing cycle cannot be changed, which is not accurate according to the ground truth.

### expertwritten-0076 — factuality=0.00, recall=0.000, grounded=1.000
- Q: Im having trouble updating the terms & conditions checkbox at checkout in Wix Stores. I confirmed that I have a "Products" section in my sites dashboard.
- 生成: Hi there! Thanks for reaching out.

Currently, **Wix Stores does not allow you to add or customize a Terms & Conditions checkbox directly on the checkout page**. This means you can't add a policy checkbox (like "I agree to the terms and conditions") at checkout — even if you have a "Products" sectio
- 金标: To update the terms & conditions checkbox at checkout in Wix Stores, you can follow these steps:

1. Go to your site's dashboard and navigate to the Checkout Settings.
2. Click on 'Customize your checkout'.
3. Click on 'Policies'.
4. Select the checkbox next to the 'Terms & Conditions' policy you wa
- judge: n=3; The generated answer contradicts the ground truth by stating that it is not possible to add or customize a Terms & Conditions checkbox at checkout, while the ground truth provides specific steps for doing so.

### expertwritten-0167 — factuality=0.13, recall=0.000, grounded=0.733
- Q: Im experiencing unwanted gaps at the bottom of my page when I publish it on the desktop version using the Wix Editor.
- 生成: The gap at the bottom of your page on the desktop version is likely due to your site's content being shorter than the viewport height, which creates empty space below the footer. Here’s how to fix it:

### ✅ Solutions to Remove the Gap Below Your Footer:

1. **Add More Content to Your Page**  
   In
- 金标: If your dynamic item page has a large space or gap at the bottom, it's usually because item pages are different lengths, and the layout was not edited in the shortest item page. To prevent this, design according to the shortest item, in its respective item page, and use strips instead of placing ele
- judge: n=3; The generated answer does not address the core issue of designing according to the shortest item and using strips as suggested in the ground truth.

### expertwritten-0059 — factuality=0.17, recall=1.000, grounded=0.500
- Q: I would like to know the cost of 1 business starter Google Workspace email.
- 生成: The cost of a **Google Workspace Business Starter** email plan (1 user) through Wix is **$6 per month** or **$60 per year** (billed annually).

This includes:
- 1 personalized business email @ your domain
- 30 GB of cloud storage per user
- Full access to Google Workspace tools (Gmail, Calendar, Dri
- 金标: To purchase a Google Workspace business email:

[Go to Business Email](https://manage.wix.com/account/mailboxes) in your Wix account.
Click Get a Business Email.
Note: If you have more than one domain, select the relevant domain from the list and click Select.
Set the quantity of business emails you
- judge: n=3; The generated answer provides the cost and some features but misses the step-by-step process for purchasing the email as detailed in the ground truth.
