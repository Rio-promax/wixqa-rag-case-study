# 17 轮审核：独立补词方案

- 送审文件：`data\cache\exp_terms_deepseek_v41.jsonl`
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
| 词总数 / 去重 | 2352 / 1385 | |
| 每题词数 min/中位/max | 10 / 12 / 12 | |
| term 编造率 | 0.001 | 一个 term 的所有 token 都不在索引词表 |
| token 编造率 | 0.003 | 更严格 |
| 泛词率 | 0.780 | 平均 IDF<3 或某 token 出现在 >5% 的文章 |
| 平均 IDF / 中位 IDF | 2.71 / 2.56 | 越高越有区分度 |

高频重复词（前 15）：wix editor×68, wix payments×37, wix studio×29, wix stores×28, wix dashboard×15, premium plan×14, payment methods×14, publish site×14, wix bookings×13, site menu×13, payouts×13, publish×12, editor x×12, accept payments×11, wix payments dashboard×11

## 三、效果复算（同口径，k=10）

| 臂 | 全命中 | 任中 |
|---|---:|---:|
| dense_orig | 0.725 | 0.825 |
| bm25_orig | 0.535 | 0.630 |
| bm25_ds | 0.700 | 0.790 |
| bm25_sub | 0.700 | 0.790 |
| rrf_asym_ds | 0.800 | 0.885 |
| rrf_asym_sub | 0.800 | 0.885 |
| rrf_sub_w15 | 0.795 | 0.890 |

## 四、与既有 DeepSeek 方案对照

- **sub_vs_ds_bm25**：涨 0 / 跌 0　涨=[]　跌=[]
- **sub_vs_ds_rrf**：涨 0 / 跌 0　涨=[]　跌=[]
- **sub_vs_dense_rrf**：涨 25 / 跌 10　涨=['expertwritten-0004', 'expertwritten-0005', 'expertwritten-0021', 'expertwritten-0027', 'expertwritten-0049', 'expertwritten-0052', 'expertwritten-0057', 'expertwritten-0058']　跌=['expertwritten-0000', 'expertwritten-0020', 'expertwritten-0040', 'expertwritten-0089', 'expertwritten-0131', 'expertwritten-0135', 'expertwritten-0143', 'expertwritten-0148']

金标 BM25 名次：改善 0 题 / 变差 0 题 / 共 200 题。

## 五、抽样

### expertwritten-0187
- 问：I want to customize the email template for my thank you emails in automations.
- 补词：`Thank You Email, Automation, Email Template, Customize Email, Trigger, Automation Flow, Email Customization, Wix Automations, Email Editor, Sender Details, Email Content, Save Automation`
- 金标：90eae85f4fbd197949ba2e9df3bf31e05d40e77ffa0aa9022e4b1b0e44e5739a The New Automation Builder: Customizing Automated Emails
- BM25 sub top10：Wix Automations: Customizing Automated Emails; The New Automation Builder: Customizing Automated Emails; Wix Forms: Creating Automated Responses for Form Submissions; Wix Automations: Sending Automated Emails to Contacts After Form Submissions; The New Automation Builder: Creating an Automation
- 命中：ds=True sub=True rrf=True

### expertwritten-0132
- 问：Im having trouble removing a lightbox I added for subscriptions in the Wix Editor.
- 补词：`Lightbox, Wix Editor, Delete Lightbox, Remove Lightbox, Lightbox Settings, Subscriptions, Pricing Plans, Site Pages, Hidden Elements, Layers Panel, Right-Click Menu, Publish Site`
- 金标：7be79d27b2ef237124f1629a4f23d8b41c90ebf31dc773ca90e86aadb95fa09f Wix Editor: Managing Your Lightboxes
- BM25 sub top10：Editor X: Using Lightboxes; Wix Editor: Managing Your Lightboxes; Studio Editor: Using Lightboxes; Wix Editor: Adding and Setting up a Lightbox; Wix Editor: Creating a Full Screen Pop-Up Menu
- 命中：ds=True sub=True rrf=True

### expertwritten-0032
- 问：I need to update the og:image for my entire site to ensure the correct image appears when the link is posted on social media. I also want to know if this will affect the image when the link is posted in an email or on Instagram.
- 补词：`og:image, Social Share, Social Media Image, Site Image, Wix SEO, Social Preview, Facebook Share, Instagram, Email, Wix Editor, Upload Image, Media Manager`
- 金标：7a2109a7643cefe52eaad4779d868dd6fc845b8ab32bc8f131c4c63d53cb7456 Wix Editor: Changing Your Og:Image
- BM25 sub top10：Wix Forum: Sharing Forum Posts on Social Media; Wix Editor: Changing Your Og:Image; Customizing the Social Share Settings for Your Site's Pages; Wix Blog: Sharing a Blog Post on Social Media; Wix Editor Request: Customizing the Og:Image for Instagram, WhatsApp, and iMessage
- 命中：ds=True sub=True rrf=True

### expertwritten-0072
- 问：Im having trouble finding the address section in the rooms of Wix Hotels. Can you help me with this?
- 补词：`Wix Hotels, Rooms, Address, Room Details, Location, Property Address, Edit Room, Hotel Settings, Wix Hotels by HotelRunner, Address Field, Save`
- 金标：b3e00d9ee8731d8ba3a2b6a598661814748800e26861ceae1043dd13aedcf7be Renting Multiple Properties in Different Locations
- BM25 sub top10：Wix Hotels by HotelRunner: Adding and Setting up Your Hotel; Renting Multiple Properties in Different Locations; Wix Hotels by HotelRunner: Connecting Pitchup.com to Your Site; Wix Hotels by HotelRunner: Connecting Expedia to Your Site; Wix Hotels by HotelRunner: Connecting Agoda to Your Site
- 命中：ds=True sub=True rrf=True

### expertwritten-0189
- 问：Im having trouble removing the collapsible text in the Wix Editor. I need help with identifying the Layers icon.
- 补词：`Collapsible Text, Wix Editor, Layers icon, Layers panel, Hide, Delete, Element, Toolbar, Context Menu, Wix Studio, Editor X`
- 金标：0c7a0fe78a0902c8b6c608792cd420cad12d1930769664eb7cd6fbc776a5eef5 Wix Editor: Using the Layers Panel
- BM25 sub top10：Editor X: Using the Layers Panel; Studio Editor: Working With Layers; Wix Editor: Troubleshooting Buttons; Wix Editor: Using the Editor Tools; Wix SEO Setup Checklist: Adding Missing Alt Text to Your Images
- 命中：ds=True sub=True rrf=False

### expertwritten-0043
- 问：I want to know how to add or mark a certain item as low in stock in my Wix shoe store.
- 补词：`Inventory Management, Low Stock Alert, Track Inventory, Product Inventory, Inventory Settings, Out of Stock, Stock Quantity, Inventory Threshold, Wix Stores, Product Variants, Inventory Status, Low Stock Notification`
- 金标：c71c2c71e9442d4007e45716aa6e8f4826f19a00e850c8b742bd10aa6090a1e5 Wix Stores: Managing Inventory Using the Wix App
- BM25 sub top10：Wix Stores: Setting How You Manage Inventory for a Product; Wix Stores: Managing Inventory Using the Wix App; Wix Restaurants: Tracking Your Inventory with Square POS; Wix Stores: Adding and Customizing Product Options; Wix Stores POS: Managing Inventory for Mobile POS Sales
- 命中：ds=True sub=True rrf=True

### expertwritten-0111
- 问：The user is inquiring about connecting Google Analytics 4 with their Wix site.
- 补词：`Google Analytics, GA, Wix Analytics, Tracking Tools, Marketing Integrations, Google Analytics Integration, Measurement ID, Data Stream, Property Settings, Connect Google Analytics, Site Verification, Enhanced Measurement`
- 金标：e63fe24104428cb2bb94d1087fbb7a9c7136f0c028f7a441bbfeb33357069d25 Upgrading Universal Analytics to Google Analytics 4 (GA4)
- BM25 sub top10：Upgrading Universal Analytics to Google Analytics 4 (GA4); Tracking Events on Your Wix Site with a Google Analytics Property; Checklist for Migrating from Universal Analytics to Google Analytics 4; Troubleshooting Google Analytics; Improving Conversion Tracking with Google Analytics
- 命中：ds=True sub=True rrf=False

### expertwritten-0030
- 问：I need to temporarily remove the quick action button from the mobile view as I have not set it up yet.
- 补词：`Quick Action Button, Mobile View, Wix Mobile App, Hide Element, Mobile Editor, Wix Studio, Site Menu, Mobile Layout, Element Visibility, Wix Editor`
- 金标：bce5e3d829fe6eebd5fb2585b008cac096b48072d7cc5971ff31e72941fef5ae Wix Editor: Managing Your Quick Action Bar
- BM25 sub top10：Wix Editor: About the Mobile Editor; Wix Editor: Managing Your Quick Action Bar; Tracking Quick Action Bar Events with Google Analytics; Wix Editor: Adding a Link to WhatsApp on Your Site; Wix Member Apps: Customizing Your Site on the Member Apps
- 命中：ds=True sub=True rrf=True

### expertwritten-0071
- 问：Im having trouble figuring out which PayPal account is connected to my site and where a payment went after connecting a second account.
- 补词：`PayPal, Wix Payments, Payment Methods, Accept Payments, Connected Account, Business Account, Payouts, Transaction Details, Payment History, Wix Dashboard, Settings, Change Payment Provider`
- 金标：ad7a6f1f5851bf2c4bc738d6223bb1546e78c7b7f3317d721b67181cd675c5a8 Using a Different Account with the Same Payment Provider; d487a621f0535cd8d7c717d614c18d36b49841066c8dd641967d05be5205b6c9 Getting an Overview of Your Payments
- BM25 sub top10：Connecting PayPal as a Payment Provider; Troubleshooting Pending PayPal Payments; Connecting PayWay by Hrvatski Telekom as a Payment Provider; Connecting MONEI as a Payment Provider; Wix App: Connecting a Payment Method
- 命中：ds=False sub=False rrf=False

### expertwritten-0120
- 问：I would like to know how to change my payment provider for my Wix site after funds have been sent for an order.
- 补词：`Wix Payments, Payment Provider, Accept Payments, Payouts, Change Payment Provider, Payment Settings, Orders, Wix Dashboard, Payment Methods, Connected Payment Accounts, Transaction Fees, Refunds`
- 金标：f971216b06eba45cab4e5bdea5cea4196024af8360a81ed603a36266bbc6f926 Changing Your Payment Provider for Accepting Credit Card Payments; 085e4d36ca87e3caa5403c4a9fd6e2e147826bf93f1bb909f23e8f2f0167aab4 Setting up Your Payment Method in Wix Hotels
- BM25 sub top10：Connecting Paytm for Business as a Payment Provider; Connecting Bankful as a Payment Provider for Cryptocurrency, Wallet and Credit Card Payments; Connecting KOMOJU as a Payment Provider; Connecting Paystack as a Payment Provider; Connecting Oceanpayment as a Payment Provider
- 命中：ds=False sub=False rrf=False
