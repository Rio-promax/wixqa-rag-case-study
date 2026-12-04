# 17 轮深度审核：显著性、消融、归因

## 一、各臂全命中（k=10）

| 臂 | 全命中 | 题数 | 说明 |
|---|---:|---:|---|
| dense | 0.725 | 145 | 纯向量，原句 |
| ds_full | 0.700 | 140 | 旧方案（DS）+ 原句，BM25 |
| sub_full | 0.735 | 147 | 新方案 + 原句，BM25 |
| sub_dedup | 0.735 | 147 | 新方案，token 去重后（破坏隐式加权） |
| sub_title_only | 0.655 | 131 | 只保留第一条（标题式短语）+ 原句 |
| sub_first3 | 0.705 | 141 | 前三条 + 原句 |
| sub_no_brand | 0.715 | 143 | 去掉含 wix 的 term + 原句 |
| ds_full_rrf | 0.800 | 160 | 旧方案 + 向量原句 RRF 1:1 |
| sub_full_rrf | 0.825 | 165 | 新方案 + 向量原句 RRF 1:1 |

## 二、显著性（配对，n=200）

| 对比 | Δ(pp) | 涨/跌 | McNemar p | bootstrap 95% CI | 显著 |
|---|---:|---|---:|---|---|
| sub_full_vs_ds_full | +3.50 | 18/11 | 0.265 | [-1.50, +9.00] | 否 |
| sub_full_rrf_vs_ds_full_rrf | +2.50 | 10/5 | 0.302 | [-1.00, +6.50] | 否 |
| sub_full_vs_dense | +1.00 | 26/24 | 0.888 | [-6.00, +8.00] | 否 |

## 三、分层

| 子集 | n | dense | BM25 旧 | BM25 新 | RRF 旧 | RRF 新 |
|---|---:|---:|---:|---:|---:|---:|
| single | 148 | 0.831 | 0.770 | 0.791 | 0.872 | 0.905 |
| multi | 52 | 0.423 | 0.500 | 0.577 | 0.596 | 0.596 |

## 四、标题复现率（记忆嫌疑）

- 与某个金标标题 Jaccard ≥ 0.95（几乎逐字）：**5 / 200**
- 0.6 ≤ Jaccard < 0.95（大致复现）：**21 / 200**
- Jaccard < 0.3（完全不同）：**97 / 200**

示例：
- `expertwritten-0002` J=0.60：补 `Upgrading Email Plan` ／ 金标标题 `Email Marketing: Upgrading Your Email Marketing Plan`
- `expertwritten-0003` J=0.67：补 `Wix Bookings` ／ 金标标题 `Wix Bookings: About Wix Bookings`
- `expertwritten-0008` J=1.00：补 `Wix Account: Recovering Your Account` ／ 金标标题 `Recovering Your Wix Account`
- `expertwritten-0015` J=0.62：补 `Wix Bookings: Creating and Managing Service Categories` ／ 金标标题 `Wix Bookings: Managing Services and Categories`
- `expertwritten-0017` J=0.67：补 `CMS: Deleting Collection Items` ／ 金标标题 `CMS: Deleting Items in a Collection`
- `expertwritten-0019` J=0.70：补 `Wix Payments: Adding Funds to Your Account` ／ 金标标题 `Adding Funds to Cover Refunds in Your Wix Payments Account`
- `expertwritten-0026` J=0.83：补 `Wix Stores: Restoring Deleted Products` ／ 金标标题 `Wix Stores Request: Restoring Deleted Products`
- `expertwritten-0047` J=0.75：补 `Wix Payments: Refunding Payments` ／ 金标标题 `Wix Payments: Refunding Customers`