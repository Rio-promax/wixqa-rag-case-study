# 33 · JEV 证据充分性路由对齐报告（probe60）

- 阶段 1：`runs/33_v5_sol_direct_p60/v5_sol_deep_mt1500.jsonl`（作答/评委均 gpt-6.1-sol，同族自评风险）
- 阶段 2：`runs/33_v5_sol_direct_p60/jev_routing_p60.jsonl`（每题 1 次 JEV，无文本生成）
- CR 来源：R32 `runs/32_v4_4_p60/v4_4_deep_mt1500_sol.jsonl`；阶段 1 用 `--skip-cr`，其 CR 为 null
- 路由默认 τ=0.5；AUROC 约定：低分为正类，判别分数用 `-p_sufficient`（即 JEV 分数越低越判低分）

## 1. 逐题对齐总表（τ=0.5）

| qid | F(阶段1) | G(阶段1) | CR(R32) | p_sufficient | p_partial | p_hard | route | escalation_reason |
|---|---:|---:|---:|---:|---:|---:|---|---|
| expertwritten-0000 | 1.000 | 1.000 | 1.000 | 0.750 | 0.690 | 0.070 | AUTO_ANSWER | NONE |
| expertwritten-0003 | 0.783 | 0.960 | 1.000 | 0.420 | 0.650 | 0.360 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0011 | 0.670 | 1.000 | 1.000 | 0.290 | 0.610 | 0.430 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0013 | 0.710 | 1.000 | 0.970 | 0.670 | 0.660 | 0.090 | AUTO_ANSWER | NONE |
| expertwritten-0022 | 1.000 | 1.000 | 1.000 | 0.420 | 0.630 | 0.150 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0027 | 0.000 | 1.000 | 0.750 | 0.250 | 0.570 | 0.520 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0029 | 1.000 | 0.950 | 1.000 | 0.290 | 0.610 | 0.460 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0032 | 0.983 | 0.820 | 1.000 | 0.540 | 0.690 | 0.140 | AUTO_ANSWER | NONE |
| expertwritten-0034 | 0.400 | 1.000 | 1.000 | 0.370 | 0.670 | 0.100 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0035 | 1.000 | 1.000 | 1.000 | 0.430 | 0.610 | 0.160 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0040 | 1.000 | 1.000 | 1.000 | 0.490 | 0.630 | 0.270 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0054 | 0.833 | 1.000 | 0.800 | 0.310 | 0.620 | 0.460 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0055 | 1.000 | 1.000 | 1.000 | 0.350 | 0.620 | 0.120 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0058 | 0.233 | 1.000 | 0.200 | 0.120 | 0.600 | 0.430 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0061 | 0.417 | 1.000 | 0.900 | 0.450 | 0.640 | 0.140 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0069 | 1.000 | 1.000 | 1.000 | 0.440 | 0.600 | 0.270 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0075 | 0.983 | 1.000 | 1.000 | 0.530 | 0.620 | 0.180 | AUTO_ANSWER | NONE |
| expertwritten-0076 | 1.000 | 1.000 | 1.000 | 0.490 | 0.620 | 0.280 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0079 | 0.407 | 1.000 | 0.530 | 0.310 | 0.620 | 0.390 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0080 | 1.000 | 1.000 | 1.000 | 0.210 | 0.590 | 0.420 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0084 | 1.000 | 1.000 | 1.000 | 0.540 | 0.680 | 0.150 | AUTO_ANSWER | NONE |
| expertwritten-0088 | 0.740 | 0.920 | 0.650 | 0.250 | 0.690 | 0.220 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0090 | 0.943 | 0.900 | 1.000 | 0.270 | 0.650 | 0.380 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0093 | 1.000 | 1.000 | 1.000 | 0.720 | 0.660 | 0.130 | AUTO_ANSWER | NONE |
| expertwritten-0094 | 0.903 | 1.000 | 0.850 | 0.260 | 0.650 | 0.320 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0096 | 0.850 | 1.000 | 0.800 | 0.470 | 0.650 | 0.160 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0098 | 0.357 | 1.000 | 0.500 | 0.300 | 0.640 | 0.310 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0102 | 0.433 | 0.960 | 0.380 | 0.140 | 0.590 | 0.280 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0103 | 0.747 | 1.000 | 1.000 | 0.270 | 0.600 | 0.350 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0106 | 0.607 | 1.000 | 0.600 | 0.450 | 0.650 | 0.110 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0107 | 0.743 | 0.900 | 0.750 | 0.210 | 0.620 | 0.520 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0108 | 0.807 | 1.000 | 0.670 | 0.330 | 0.600 | 0.320 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0110 | 0.450 | 1.000 | 0.500 | 0.450 | 0.630 | 0.340 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0113 | 0.433 | 1.000 | 0.330 | 0.370 | 0.700 | 0.130 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0117 | 0.970 | 1.000 | 1.000 | 0.260 | 0.610 | 0.320 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0119 | 0.977 | 1.000 | 1.000 | 0.640 | 0.660 | 0.190 | AUTO_ANSWER | NONE |
| expertwritten-0122 | 0.860 | 0.960 | 0.700 | 0.690 | 0.670 | 0.160 | AUTO_ANSWER | NONE |
| expertwritten-0126 | 0.267 | 1.000 | 0.500 | 0.340 | 0.640 | 0.150 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0132 | 1.000 | 0.920 | 1.000 | 0.590 | 0.600 | 0.180 | AUTO_ANSWER | NONE |
| expertwritten-0133 | 0.800 | 1.000 | 0.600 | 0.510 | 0.650 | 0.120 | AUTO_ANSWER | NONE |
| expertwritten-0134 | 0.943 | 1.000 | 1.000 | 0.450 | 0.630 | 0.220 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0140 | 0.950 | 1.000 | 1.000 | 0.410 | 0.680 | 0.170 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0147 | 0.400 | 1.000 | 1.000 | 0.130 | 0.580 | 0.510 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0148 | 0.953 | 1.000 | 1.000 | 0.460 | 0.600 | 0.230 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0149 | 0.000 | 1.000 | 0.000 | 0.260 | 0.610 | 0.240 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0150 | 0.350 | 0.950 | 1.000 | 0.210 | 0.560 | 0.400 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0153 | 1.000 | 0.980 | 1.000 | 0.410 | 0.620 | 0.110 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0164 | 1.000 | 1.000 | 1.000 | 0.430 | 0.620 | 0.060 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0167 | 0.000 | 1.000 | 1.000 | 0.480 | 0.610 | 0.170 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0168 | 1.000 | 1.000 | 1.000 | 0.210 | 0.590 | 0.260 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0170 | 0.880 | 1.000 | 0.800 | 0.350 | 0.570 | 0.330 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0173 | 0.800 | 1.000 | 0.900 | 0.560 | 0.640 | 0.190 | AUTO_ANSWER | NONE |
| expertwritten-0176 | 0.850 | 1.000 | 0.750 | 0.760 | 0.690 | 0.080 | AUTO_ANSWER | NONE |
| expertwritten-0177 | 0.757 | 1.000 | 0.750 | 0.370 | 0.610 | 0.130 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0178 | 0.840 | 1.000 | 1.000 | 0.530 | 0.690 | 0.090 | AUTO_ANSWER | NONE |
| expertwritten-0182 | 0.817 | 1.000 | 0.750 | 0.290 | 0.600 | 0.380 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0184 | 1.000 | 1.000 | 1.000 | 0.690 | 0.650 | 0.130 | AUTO_ANSWER | NONE |
| expertwritten-0192 | 1.000 | 0.940 | 1.000 | 0.400 | 0.630 | 0.330 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0196 | 0.100 | 1.000 | 0.130 | 0.460 | 0.620 | 0.170 | ESCALATE_TO_HUMAN | PARTIAL_MISSING_BRANCH |
| expertwritten-0198 | 0.877 | 0.900 | 0.900 | 0.520 | 0.640 | 0.150 | AUTO_ANSWER | NONE |

## 2. 判别区分度（p_sufficient 越低 = 材料越不足）

| 目标 | n | Spearman | Pearson | AUROC(-p_sufficient) | τ=0.5 低分拦截召回 |
|---|---:|---:|---:|---:|---:|
| F（阶段1） | 60 | 0.357 | 0.370 | 0.722 | 1.000 |
| CR（R32） | 60 | 0.177 | 0.277 | 0.715 | 1.000 |

## 3. 阈值扫描：Coverage × F@Auto（τ=0.5 路由字段见第 1 节）

| τ | Coverage(放行60题占比) | F@Auto | F@Escalate | 低F(<0.7)拦截召回 | 低CR(<0.6)拦截召回 |
|---:|---:|---:|---:|---:|---:|
| 0.3 | 43/60 (71.7%) | 0.7878 | 0.6441 | 0.412 | 0.333 |
| 0.4 | 33/60 (55.0%) | 0.8404 | 0.6330 | 0.706 | 0.778 |
| 0.5 | 15/60 (25.0%) | 0.9120 | 0.6921 | 1.000 | 1.000 |
| 0.6 | 7/60 (11.7%) | 0.9138 | 0.7250 | 1.000 | 1.000 |
| 0.7 | 3/60 (5.0%) | 0.9500 | 0.7364 | 1.000 | 1.000 |
| 0.8 | 0/60 (0.0%) | n/a | 0.7471 | 1.000 | 1.000 |

## 4. 两类转人工原因抽检（τ=0.5）

说明：抽检以 R32 的 CR 和阶段 1 的 F 作为一致性代理，非人工金标裁定。
PARTIAL_MISSING_BRANCH 预期主流程材料仍在（CR 通常 ≥0.6）；INSUFFICIENT_HARD_CASE 预期 CR 或 F 偏低。

### PARTIAL_MISSING_BRANCH：45 题；代理一致 36/45（判据 CR ≥ 0.6）

| qid | p_partial | p_hard | F | G | CR | 阶段1 factuality_reason（截断） | R32 context_recall_reason（截断） |
|---|---:|---:|---:|---:|---:|---|---|
| expertwritten-0003 | 0.650 | 0.360 | 0.783 | 0.960 | 1.000 | n=3; The answer covers Wix Stores and Wix Bookings’ online scheduling role, but omits that Bookings accepts se | Doc 5 covers Wix Stores’ professional eCommerce tools, and Doc 4 fully covers Wix Bookings’ online scheduling  |
| expertwritten-0011 | 0.610 | 0.430 | 0.670 | 1.000 | 1.000 | n=3; It covers using a supported browser and the Wix Technical Assistant, but omits checking publishing errors | All three core components—publishing-error guidance, supported-browser checks, and Wix Technical Assistant tro |
| expertwritten-0022 | 0.630 | 0.150 | 1.000 | 1.000 | 1.000 | n=3; The answer accurately covers all reordering steps, the site-wide category order effect, and the Category  | The context includes all core steps for reordering category products and overriding their order through the Ca |
| expertwritten-0027 | 0.570 | 0.520 | 0.000 | 1.000 | 0.750 | n=3; The answer gives Portfolio project-selection instructions instead of the required CMS backup restoration  | The context includes six of the eight core steps but omits clicking 'Yes, I am sure' to confirm and the final  |
| expertwritten-0029 | 0.610 | 0.460 | 1.000 | 0.950 | 1.000 | n=3; The answer accurately states that the account type cannot be changed in settings, Customer Care can switc | Doc 2 includes all components: account types cannot be changed directly after setup, Customer Care can switch  |

### INSUFFICIENT_HARD_CASE：0 题

## 5. 风险提示

- 阶段 1 作答与评委同为 gpt-6.1-sol，存在同族自评（self-preference）风险；F 只作内部上限摸底。
- JEV 概率是判别器打分，不是金标；阈值扫描为离线观察，未做异构评委复核。
