# R43 · 后置验证拦截对比：JEV 改问法 vs 轻量 LLM 质检（120 题）

所有数字从 `runs/42_jev_routing_v2_120/jev_armP_post_120.jsonl` 与本目录两份新 jsonl 现算；
冻结题集 = probe60 + probe60_v2（n=120，交集 0，F=0.8792），剩余 80 题未触碰。
风险分统一为「越大越该拦」；无硬红线，按连续风险分排序使**实际放行率 == 目标 Coverage**。

## 1. 排序区分度三方对比

| 臂 | 风险分口径 | AUROC(F<0.7) | 90% CI | AUROC(F<0.5) | AUROC(CR<0.6) | Spearman(risk,-F) |
|---|---|---:|---|---:|---:|---:|
| P | R42 score_only | 0.7419 | [0.6297, 0.8447] | 0.7851 | 0.7086 | 0.188 |
| J2 | defect_severity/3（逆向） | 0.6343 | [0.5202, 0.7476] | 0.6265 | 0.5255 | 0.230 |
| L1 | risk_score/10（异构 LLM） | 0.6160 | [0.4963, 0.7359] | 0.7354 | 0.5150 | 0.173 |

配对 ΔAUROC（前者−后者，5,000 bootstrap，seed=0）：

| 对比 | ΔAUROC(F<0.7) | 90% CI | ΔAUROC(F<0.5) | 90% CI |
|---|---:|---|---:|---|
| J2-P | -0.1076 | [-0.2250, 0.0138] | -0.1586 | [-0.3236, -0.0051] |
| L1-J2 | -0.0183 | [-0.1463, 0.1138] | 0.1089 | [-0.0128, 0.2386] |
| L1-P | -0.1259 | [-0.2651, 0.0109] | -0.0497 | [-0.2488, 0.1244] |

## 2. 真实 Coverage × Quality（无硬红线，放行率=目标）

### P

| Coverage | 实际放行 | F@Auto | ΔF@Auto | F@Escalate | F<0.7 拦截(/16) | F<0.5 拦截(/6) | 严重漏放 qid |
|---:|---:|---:|---:|---:|---:|---:|---|
| 70% | 84/120 | 0.9163 | 0.0371 | 0.7927 | 10/16 | 5/6 | 0196 |
| 75% | 90/120 | 0.9103 | 0.0311 | 0.7860 | 9/16 | 4/6 | 0144, 0196 |
| 80% | 96/120 | 0.8992 | 0.0200 | 0.7992 | 6/16 | 3/6 | 0126, 0144, 0196 |
| 85% | 102/120 | 0.9005 | 0.0213 | 0.7585 | 6/16 | 3/6 | 0126, 0144, 0196 |
| 90% | 108/120 | 0.8912 | 0.0120 | 0.7708 | 4/16 | 2/6 | 0126, 0144, 0149, 0196 |
| 默认 route | 108/120 | 0.8795 | 0.0003 | 0.8761 | 2/16 | 1/6 | 0027, 0126, 0144, 0149, 0196 |

### J2

| Coverage | 实际放行 | F@Auto | ΔF@Auto | F@Escalate | F<0.7 拦截(/16) | F<0.5 拦截(/6) | 严重漏放 qid |
|---:|---:|---:|---:|---:|---:|---:|---|
| 70% | 84/120 | 0.8925 | 0.0133 | 0.8481 | 7/16 | 3/6 | 0126, 0149, 0196 |
| 75% | 90/120 | 0.8910 | 0.0118 | 0.8439 | 6/16 | 3/6 | 0126, 0149, 0196 |
| 80% | 96/120 | 0.8901 | 0.0109 | 0.8357 | 5/16 | 3/6 | 0126, 0149, 0196 |
| 85% | 102/120 | 0.8851 | 0.0059 | 0.8459 | 3/16 | 2/6 | 0126, 0144, 0149, 0196 |
| 90% | 108/120 | 0.8887 | 0.0095 | 0.7936 | 3/16 | 2/6 | 0126, 0144, 0149, 0196 |
| 默认 route | 71/120 | 0.8770 | -0.0022 | 0.8824 | 6/16 | 2/6 | 0027, 0126, 0149, 0196 |

### L1

| Coverage | 实际放行 | F@Auto | ΔF@Auto | F@Escalate | F<0.7 拦截(/16) | F<0.5 拦截(/6) | 严重漏放 qid |
|---:|---:|---:|---:|---:|---:|---:|---|
| 70% | 84/120 | 0.9105 | 0.0313 | 0.8062 | 8/16 | 5/6 | 0126 |
| 75% | 90/120 | 0.9027 | 0.0235 | 0.8086 | 7/16 | 4/6 | 0126, 0196 |
| 80% | 96/120 | 0.8893 | 0.0101 | 0.8386 | 4/16 | 3/6 | 0126, 0149, 0196 |
| 85% | 102/120 | 0.8946 | 0.0154 | 0.7919 | 4/16 | 3/6 | 0126, 0149, 0196 |
| 90% | 108/120 | 0.8945 | 0.0153 | 0.7411 | 3/16 | 2/6 | 0081, 0126, 0149, 0196 |
| 默认 route | 45/120 | 0.9068 | 0.0276 | 0.8626 | 12/16 | 5/6 | 0126 |

### 双向跨集折外（train 定阈值 → 冻结测另一半）

| 臂 | Coverage | 方向 | 测试实际放行 | F@Auto | F<0.7 拦截(/16) | F<0.5 拦截(/6) |
|---|---:|---|---:|---:|---:|---:|
| P | 70% | probe60->probe60_v2 | 46/60 | 0.9473 | 5/16 | 2/6 |
| P | 70% | probe60_v2->probe60 | 41/60 | 0.8863 | 5/16 | 3/6 |
| P | 75% | probe60->probe60_v2 | 49/60 | 0.9186 | 2/16 | 1/6 |
| P | 75% | probe60_v2->probe60 | 41/60 | 0.8863 | 5/16 | 3/6 |
| P | 80% | probe60->probe60_v2 | 51/60 | 0.9218 | 2/16 | 1/6 |
| P | 80% | probe60_v2->probe60 | 43/60 | 0.8867 | 5/16 | 3/6 |
| P | 85% | probe60->probe60_v2 | 52/60 | 0.9233 | 2/16 | 1/6 |
| P | 85% | probe60_v2->probe60 | 49/60 | 0.8744 | 4/16 | 2/6 |
| P | 90% | probe60->probe60_v2 | 54/60 | 0.9214 | 2/16 | 1/6 |
| P | 90% | probe60_v2->probe60 | 54/60 | 0.8611 | 2/16 | 1/6 |
| J2 | 70% | probe60->probe60_v2 | 47/60 | 0.9265 | 2/16 | 2/6 |
| J2 | 70% | probe60_v2->probe60 | 38/60 | 0.8543 | 5/16 | 1/6 |
| J2 | 75% | probe60->probe60_v2 | 49/60 | 0.9229 | 2/16 | 2/6 |
| J2 | 75% | probe60_v2->probe60 | 40/60 | 0.8502 | 4/16 | 1/6 |
| J2 | 80% | probe60->probe60_v2 | 53/60 | 0.9131 | 1/16 | 1/6 |
| J2 | 80% | probe60_v2->probe60 | 42/60 | 0.8516 | 4/16 | 1/6 |
| J2 | 85% | probe60->probe60_v2 | 55/60 | 0.9146 | 1/16 | 1/6 |
| J2 | 85% | probe60_v2->probe60 | 46/60 | 0.8528 | 3/16 | 1/6 |
| J2 | 90% | probe60->probe60_v2 | 55/60 | 0.9146 | 1/16 | 1/6 |
| J2 | 90% | probe60_v2->probe60 | 48/60 | 0.8517 | 2/16 | 1/6 |
| L1 | 70% | probe60->probe60_v2 | 39/60 | 0.9426 | 4/16 | 2/6 |
| L1 | 70% | probe60_v2->probe60 | 52/60 | 0.8536 | 1/16 | 1/6 |
| L1 | 75% | probe60->probe60_v2 | 39/60 | 0.9426 | 4/16 | 2/6 |
| L1 | 75% | probe60_v2->probe60 | 59/60 | 0.8670 | 1/16 | 1/6 |
| L1 | 80% | probe60->probe60_v2 | 39/60 | 0.9426 | 4/16 | 2/6 |
| L1 | 80% | probe60_v2->probe60 | 59/60 | 0.8670 | 1/16 | 1/6 |
| L1 | 85% | probe60->probe60_v2 | 44/60 | 0.9316 | 3/16 | 2/6 |
| L1 | 85% | probe60_v2->probe60 | 59/60 | 0.8670 | 1/16 | 1/6 |
| L1 | 90% | probe60->probe60_v2 | 57/60 | 0.9129 | 1/16 | 0/6 |
| L1 | 90% | probe60_v2->probe60 | 59/60 | 0.8670 | 1/16 | 1/6 |

## 3. 16 道 F<0.7 低分题逐题三方对照（80% 放行点）

| qid | F | P 风险 | J2 风险 | L1 风险 | P 拦 | J2 拦 | L1 拦 | L1 defect_type | L1 defect_summary |
|---|---:|---:|---:|---:|:---:|:---:|:---:|---|---|
| 0027 | 0.000 | 0.287 | 0.550 | 0.700 | ✓ | ✓ | ✓ | MISSING_STEPS | The draft conflates Wix Portfolio collections with CMS collections and invents a 'Manage Projects' step inside |
| 0149 | 0.000 | 0.230 | 0.370 | 0.500 | ✓ | ✗ | ✗ | OMITTED_ITEMS | The draft assumes the image is a strip background or gallery without confirming the element type, and it omits |
| 0196 | 0.200 | 0.093 | 0.293 | 0.400 | ✗ | ✗ | ✗ | OMITTED_ITEMS | The draft omits the evidence's key restriction that resizing via corner handles preserves original proportions |
| 0144 | 0.217 | 0.170 | 0.467 | 0.600 | ✗ | ✓ | ✓ | OMITTED_ITEMS | The draft omits the documented troubleshooting cause for failed copy/paste: browser local storage being full,  |
| 0126 | 0.233 | 0.190 | 0.313 | 0.300 | ✗ | ✗ | ✗ | OMITTED_ITEMS | The draft omits the Wix Editor regular-menu step of clicking 'Done' after entering the item name (Doc 1 requir |
| 0081 | 0.467 | 0.593 | 0.693 | 0.600 | ✓ | ✓ | ✓ | OMITTED_ITEMS | The draft omits the documented Canadian Interac processing fee of $0.15 CAD (and the 2.7% + 0.15 CAD Interac r |
| 0058 | 0.500 | 0.150 | 0.313 | 0.400 | ✗ | ✗ | ✗ | MISSING_STEPS | The draft omits the exact dashboard path for sales reports (Sales reports are accessed via Analytics > Reports |
| 0018 | 0.550 | 0.247 | 0.360 | 0.100 | ✓ | ✗ | ✗ | NONE | none |
| 0113 | 0.583 | 0.137 | 0.427 | 0.300 | ✗ | ✗ | ✗ | OMITTED_ITEMS | The draft omits the evidence's explicit prerequisite to review the legal requirements for Wix features before  |
| 0197 | 0.600 | 0.170 | 0.320 | 0.500 | ✗ | ✗ | ✗ | OMITTED_ITEMS | The draft omits the documented troubleshooting step for a menu item that won't update: bringing the menu to th |
| 0108 | 0.610 | 0.100 | 0.457 | 0.400 | ✗ | ✗ | ✗ | OMITTED_ITEMS | The draft omits the company-details document upload requirements from the evidence (Doc 2's company details gu |
| 0031 | 0.617 | 0.180 | 0.390 | 0.700 | ✗ | ✗ | ✓ | ACCOUNT_ACTION | The draft does not provide the actual status of chargeback #1124381935-1, which requires a private account loo |
| 0183 | 0.637 | 0.093 | 0.397 | 0.400 | ✗ | ✗ | ✗ | MISSING_STEPS | The draft omits the exact UI path for adding a table in Wix Studio (it says 'Click Add Elements on the left an |
| 0068 | 0.647 | 0.140 | 0.403 | 0.000 | ✗ | ✗ | ✗ | NONE | The draft is accurate and comprehensive, covering trigger/form selection, frequency limits, timing, contact fi |
| 0117 | 0.667 | 0.233 | 0.597 | 0.500 | ✓ | ✓ | ✗ | OMITTED_ITEMS | The evidence explicitly recommends choosing another similar-looking default font when a default font has issue |
| 0011 | 0.670 | 0.257 | 0.483 | 0.400 | ✓ | ✓ | ✗ | MISSING_STEPS | The draft gives an incorrect UI path for the menu layout fix: evidence says Menus & Pages > select page > Show |

## 4. 成本与延迟（含 R42 P 只读基线）

| 臂 | input token | output token | 合计 | 费用 USD | 费用 CNY(峰时) | 平均延迟 ms |
|---|---:|---:|---:|---:|---:|---:|
| P | 756,454 | 19,728 | 776,182 | $0.3178 | — | 882 |
| J2 | 731,734 | 17,716 | 749,450 | $0.3074 | — | 924 |
| L1 | 627,139 | 11,817 | 638,956 | $0.1858 | ¥1.34 | 2156 |

费用假设：L1 = 硅基流动 DeepSeek-V4.1-Flash 峰时 ¥2/M 输入、¥8/M 输出、¥0.04/M 缓存命中；USD 估算按 ¥7.2/$。P/J2 费用直接取 JEV usage.cost_usd。
