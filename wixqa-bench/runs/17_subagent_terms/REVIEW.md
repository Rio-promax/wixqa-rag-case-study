# 17 轮审核：独立补词方案

- 送审文件：`runs\17_subagent_terms\terms.jsonl`
- 题目数：200｜索引词表：44,024

## 一、数据完整性

| 检查 | 结果 |
|---|---|
| rows | 200 |
| unique_qid | 200 |
| dup | 0 |
| missing | 0 |
| extra | 0 |
| expanded_not_containing_question | 0 |
| empty_terms | 0 |

## 二、词级质量

| 指标 | 值 | 含义 |
|---|---:|---|
| 词总数 / 去重 | 2337 / 1595 | |
| 每题词数 min/中位/max | 7 / 12 / 14 | |
| term 编造率 | 0.003 | 一个 term 的所有 token 都不在索引词表 |
| token 编造率 | 0.003 | 更严格 |
| 泛词率 | 0.672 | 平均 IDF<3 或某 token 出现在 >5% 的文章 |
| 平均 IDF / 中位 IDF | 3.20 / 3.02 | 越高越有区分度 |

高频重复词（前 15）：wix payments×18, payment methods×15, wix stores×13, checkout×11, payment provider×11, billing×10, navigation menu×9, transactions×9, payouts×8, identity verification×8, payout×7, wix bookings×7, accepting payments×7, refunds×7, bank account×7

## 三、效果复算（同口径，k=10）

| 臂 | 全命中 | 任中 |
|---|---:|---:|
| dense_orig | 0.725 | 0.825 |
| bm25_orig | 0.535 | 0.630 |
| bm25_ds | 0.700 | 0.790 |
| bm25_sub | 0.735 | 0.805 |
| rrf_asym_ds | 0.800 | 0.885 |
| rrf_asym_sub | 0.825 | 0.905 |
| rrf_sub_w15 | 0.815 | 0.910 |

## 四、与既有 DeepSeek 方案对照

- **sub_vs_ds_bm25**：涨 18 / 跌 11　涨=['expertwritten-0011', 'expertwritten-0021', 'expertwritten-0038', 'expertwritten-0051', 'expertwritten-0067', 'expertwritten-0085', 'expertwritten-0089', 'expertwritten-0093']　跌=['expertwritten-0002', 'expertwritten-0004', 'expertwritten-0018', 'expertwritten-0027', 'expertwritten-0032', 'expertwritten-0050', 'expertwritten-0053', 'expertwritten-0054']
- **sub_vs_ds_rrf**：涨 10 / 跌 5　涨=['expertwritten-0000', 'expertwritten-0020', 'expertwritten-0069', 'expertwritten-0089', 'expertwritten-0094', 'expertwritten-0131', 'expertwritten-0143', 'expertwritten-0148']　跌=['expertwritten-0027', 'expertwritten-0080', 'expertwritten-0081', 'expertwritten-0182', 'expertwritten-0198']
- **sub_vs_dense_rrf**：涨 26 / 跌 6　涨=['expertwritten-0004', 'expertwritten-0005', 'expertwritten-0021', 'expertwritten-0049', 'expertwritten-0052', 'expertwritten-0057', 'expertwritten-0058', 'expertwritten-0062']　跌=['expertwritten-0040', 'expertwritten-0080', 'expertwritten-0135', 'expertwritten-0149', 'expertwritten-0155', 'expertwritten-0182']

金标 BM25 名次：改善 75 题 / 变差 73 题 / 共 200 题。

## 五、抽样

### expertwritten-0187
- 问：I want to customize the email template for my thank you emails in automations.
- 补词：`Automations: Customizing Thank You Email Templates, triggered emails, email marketing, Wix Automations, editing email templates, email design, autoresponder, follow-up emails, email content, personalizing emails`
- 金标：90eae85f4fbd197949ba2e9df3bf31e05d40e77ffa0aa9022e4b1b0e44e5739a The New Automation Builder: Customizing Automated Emails
- BM25 sub top10：The New Automation Builder: Customizing Automated Emails; Wix Automations: Customizing Automated Emails; Wix Hotels by HotelRunner: Customizing Your Email Templates; Wix Bookings: Managing Your Outbound Client Emails; Wix Forms: Creating Automated Responses for Form Submissions
- 命中：ds=True sub=True rrf=True

### expertwritten-0132
- 问：Im having trouble removing a lightbox I added for subscriptions in the Wix Editor.
- 补词：`Wix Editor: Deleting a Lightbox, Deleting, Lightboxes, Pop-up, Overlay, Pricing Plans, Wix Pricing Plans, Hiding, Elements, Layers`
- 金标：7be79d27b2ef237124f1629a4f23d8b41c90ebf31dc773ca90e86aadb95fa09f Wix Editor: Managing Your Lightboxes
- BM25 sub top10：Studio Editor: Using Lightboxes; Wix Editor: Adding and Setting up a Lightbox; Wix Editor: Managing Your Lightboxes; Editor X: Using Lightboxes; Wix Editor: Lightbox Ideas and Inspiration
- 命中：ds=True sub=True rrf=True

### expertwritten-0032
- 问：I need to update the og:image for my entire site to ensure the correct image appears when the link is posted on social media. I also want to know if this will affect the image when the link is posted in an email or on Instagram.
- 补词：`Wix SEO: Setting Up Social Share, social share, Open Graph, Facebook share image, updating social share, social share settings, social preview, link preview, Instagram link preview, social share image`
- 金标：7a2109a7643cefe52eaad4779d868dd6fc845b8ab32bc8f131c4c63d53cb7456 Wix Editor: Changing Your Og:Image
- BM25 sub top10：Customizing the Social Share Settings for Your Site's Pages; Wix Forum: Sharing Forum Posts on Social Media; Wix Blog: Sharing a Blog Post on Social Media; Social Media Marketing: Creating and Publishing Your Social Posts; Wix Bookings: Promoting Your Services
- 命中：ds=True sub=False rrf=True

### expertwritten-0072
- 问：Im having trouble finding the address section in the rooms of Wix Hotels. Can you help me with this?
- 补词：`Wix Hotels: Adding a Physical Address, property address, hotel address, location details, room types, editing rooms, managing rooms, accommodation address, business address, contact information, updating address`
- 金标：b3e00d9ee8731d8ba3a2b6a598661814748800e26861ceae1043dd13aedcf7be Renting Multiple Properties in Different Locations
- BM25 sub top10：Wix Hotels by HotelRunner: Adding and Setting up Your Hotel; Renting Multiple Properties in Different Locations; Wix Hotels by HotelRunner: Managing Your Reservation Settings; Adding and Managing Room Types in Wix Hotels; Adding and Setting Up Wix Hotels
- 命中：ds=True sub=True rrf=True

### expertwritten-0189
- 问：Im having trouble removing the collapsible text in the Wix Editor. I need help with identifying the Layers icon.
- 补词：`Wix Editor: Hiding and Showing Elements, Layers panel, Collapsible Text box, deleting, hiding, element layers, Show/Hide, right-click menu, Arrange, toolbar`
- 金标：0c7a0fe78a0902c8b6c608792cd420cad12d1930769664eb7cd6fbc776a5eef5 Wix Editor: Using the Layers Panel
- BM25 sub top10：Studio Editor: Working With Layers; Editor X: Using the Layers Panel; Wix Editor: Hidden Elements in Your Mobile Editor; Wix Editor: Viewing and Selecting Overlapping Elements; Editor X: Working With Layers on Your Page
- 命中：ds=True sub=True rrf=True

### expertwritten-0043
- 问：I want to know how to add or mark a certain item as low in stock in my Wix shoe store.
- 补词：`Wix Stores, inventory management, Managing Inventory, tracking inventory, stock levels, out of stock, inventory alerts, low stock notifications, product inventory, quantity, variants, inventory status, updating inventory, product availability`
- 金标：c71c2c71e9442d4007e45716aa6e8f4826f19a00e850c8b742bd10aa6090a1e5 Wix Stores: Managing Inventory Using the Wix App
- BM25 sub top10：Wix Stores: Setting How You Manage Inventory for a Product; Wix Restaurants: Tracking Your Inventory with Square POS; Wix Stores: Managing Inventory Using the Wix App; Wix Stores: Updating Inventory; Wix Retail POS: Managing Out-of-Stock Inventory
- 命中：ds=True sub=True rrf=True

### expertwritten-0111
- 问：The user is inquiring about connecting Google Analytics 4 with their Wix site.
- 补词：`GA4, Tracking ID, Measurement ID, Analytics integration, Marketing Integrations, tracking code, gtag, conversion tracking, ecommerce tracking, reports, traffic`
- 金标：e63fe24104428cb2bb94d1087fbb7a9c7136f0c028f7a441bbfeb33357069d25 Upgrading Universal Analytics to Google Analytics 4 (GA4)
- BM25 sub top10：Upgrading Universal Analytics to Google Analytics 4 (GA4); Setting Up Google Ads Remarketing & Conversion Tracking on Your Wix Site; Tracking Events on Your Wix Site with a Google Analytics Property; Tracking Google Ads Conversions Using Wix Custom Code; Troubleshooting Google Analytics
- 命中：ds=True sub=True rrf=False

### expertwritten-0030
- 问：I need to temporarily remove the quick action button from the mobile view as I have not set it up yet.
- 补词：`Wix Mobile App, Quick Actions, Hiding, Showing, Mobile Editor, Toggle, Visibility, Buttons, Action Buttons, Mobile Layout, Element Visibility, Hiding Elements, Mobile-Friendly`
- 金标：bce5e3d829fe6eebd5fb2585b008cac096b48072d7cc5971ff31e72941fef5ae Wix Editor: Managing Your Quick Action Bar
- BM25 sub top10：Wix Editor: About the Mobile Editor; Wix Member Apps: Adding and Managing Buttons in Your App; Wix Editor: Managing Your Pages in the Mobile Editor; Wix Member Apps: Customizing Your Site on the Member Apps; Wix Editor: Managing Your Quick Action Bar
- 命中：ds=True sub=True rrf=True

### expertwritten-0071
- 问：Im having trouble figuring out which PayPal account is connected to my site and where a payment went after connecting a second account.
- 补词：`Payment Providers, Accepting Payments, Payouts, Transactions, Payment History, Merchant Account, Multiple Payment Accounts, Disconnecting, Switching, PayPal Business, Payment Methods, Order Payments`
- 金标：ad7a6f1f5851bf2c4bc738d6223bb1546e78c7b7f3317d721b67181cd675c5a8 Using a Different Account with the Same Payment Provider; d487a621f0535cd8d7c717d614c18d36b49841066c8dd641967d05be5205b6c9 Getting an Overview of Your Payments
- BM25 sub top10：Connecting PayPal as a Payment Provider; Connecting MONEI as a Payment Provider; Troubleshooting Pending PayPal Payments; Connecting PayWay by Hrvatski Telekom as a Payment Provider; Wix App: Connecting a Payment Method
- 命中：ds=False sub=False rrf=False

### expertwritten-0120
- 问：I would like to know how to change my payment provider for my Wix site after funds have been sent for an order.
- 补词：`Wix Payments, payment providers, Changing Payment Providers, third-party payment providers, payout, payouts, orders, Wix Stores, Accepting Payments, payment methods, connected payment provider, switching providers, refunds`
- 金标：f971216b06eba45cab4e5bdea5cea4196024af8360a81ed603a36266bbc6f926 Changing Your Payment Provider for Accepting Credit Card Payments; 085e4d36ca87e3caa5403c4a9fd6e2e147826bf93f1bb909f23e8f2f0167aab4 Setting up Your Payment Method in Wix Hotels
- BM25 sub top10：Connecting a Payment Provider; Connecting Tranzila as a Payment Provider for Card, Google Pay and bit Payments; Connecting Oceanpayment as a Payment Provider; Payze No Longer Available to Connect as a Payment Provider; Connecting Exactly as a Payment Provider
- 命中：ds=False sub=False rrf=False
