# 30 vs 29 逐题配对（同上下文，只换 Prompt）

- 主 run：`runs/30_v4_3_deep_prompt_p60/deep_p60_sol.jsonl`（deep Prompt，F×3/G×1/`--skip-cr`）
- 基线：`runs/29_v4_3_p60/v4_3_p60_sol_r2.jsonl`（default Prompt，F×3/G×1/CR×1）
- 上下文逐题逐字相同；R30 的 CR 复用 R29，故不参与 ΔCR 检验。

| 指标 | 29-v4.3 | 30-deep |
|---|---:|---:|
| Factuality | 0.6931 | 0.7486 |
| Groundedness | 0.8368 | 0.876 |
| 平均 prompt 字符 | 8078.1333 | 8078.1333 |
| 平均 total token | 2177.9 | 2397.2 |

**配对 ΔF = 0.0556，90% bootstrap CI [+0.0218, +0.0960]（不跨 0 → 通过）**
涨 31 / 跌 13 / 平 16
truncated：R29 0 / R30 3

## 逐题 ΔF

| qid | 29 F | 30 F | ΔF | 30 trunc |
|---|---:|---:|---:|:---:|
| expertwritten-0000 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0003 | 0.700 | 0.850 | +0.150 |  |
| expertwritten-0011 | 0.350 | 0.670 | +0.320 |  |
| expertwritten-0013 | 0.917 | 0.917 | +0.000 |  |
| expertwritten-0022 | 0.967 | 0.950 | -0.017 |  |
| expertwritten-0027 | 0.000 | 0.567 | +0.567 |  |
| expertwritten-0029 | 0.983 | 1.000 | +0.017 |  |
| expertwritten-0032 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0034 | 0.563 | 0.747 | +0.183 |  |
| expertwritten-0035 | 0.660 | 0.500 | -0.160 |  |
| expertwritten-0040 | 0.500 | 0.670 | +0.170 |  |
| expertwritten-0054 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0055 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0058 | 0.200 | 0.250 | +0.050 |  |
| expertwritten-0061 | 0.900 | 0.733 | -0.167 |  |
| expertwritten-0069 | 0.880 | 0.987 | +0.107 |  |
| expertwritten-0075 | 0.877 | 1.000 | +0.123 |  |
| expertwritten-0076 | 0.900 | 1.000 | +0.100 |  |
| expertwritten-0079 | 0.450 | 0.540 | +0.090 |  |
| expertwritten-0080 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0084 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0088 | 0.433 | 0.650 | +0.217 | Y |
| expertwritten-0090 | 0.900 | 1.000 | +0.100 |  |
| expertwritten-0093 | 0.930 | 1.000 | +0.070 |  |
| expertwritten-0094 | 0.883 | 0.947 | +0.063 |  |
| expertwritten-0096 | 0.800 | 0.850 | +0.050 |  |
| expertwritten-0098 | 0.250 | 0.257 | +0.007 |  |
| expertwritten-0102 | 0.293 | 0.280 | -0.013 |  |
| expertwritten-0103 | 0.730 | 0.750 | +0.020 |  |
| expertwritten-0106 | 0.523 | 0.533 | +0.010 | Y |
| expertwritten-0107 | 0.433 | 0.533 | +0.100 | Y |
| expertwritten-0108 | 0.817 | 0.830 | +0.013 |  |
| expertwritten-0110 | 0.100 | 0.100 | +0.000 |  |
| expertwritten-0113 | 0.483 | 0.417 | -0.067 |  |
| expertwritten-0117 | 0.900 | 0.900 | +0.000 |  |
| expertwritten-0119 | 0.877 | 0.860 | -0.017 |  |
| expertwritten-0122 | 0.850 | 0.880 | +0.030 |  |
| expertwritten-0126 | 0.233 | 0.200 | -0.033 |  |
| expertwritten-0132 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0133 | 0.800 | 0.800 | +0.000 |  |
| expertwritten-0134 | 0.907 | 1.000 | +0.093 |  |
| expertwritten-0140 | 0.933 | 0.900 | -0.033 |  |
| expertwritten-0147 | 0.383 | 0.617 | +0.233 |  |
| expertwritten-0148 | 0.753 | 0.633 | -0.120 |  |
| expertwritten-0149 | 0.000 | 0.000 | +0.000 |  |
| expertwritten-0150 | 0.850 | 0.983 | +0.133 |  |
| expertwritten-0153 | 0.850 | 0.930 | +0.080 |  |
| expertwritten-0164 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0167 | 0.000 | 1.000 | +1.000 |  |
| expertwritten-0168 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0170 | 0.807 | 0.600 | -0.207 |  |
| expertwritten-0173 | 0.787 | 0.793 | +0.007 |  |
| expertwritten-0176 | 0.650 | 0.853 | +0.203 |  |
| expertwritten-0177 | 0.513 | 0.640 | +0.127 |  |
| expertwritten-0178 | 0.680 | 0.550 | -0.130 |  |
| expertwritten-0182 | 0.333 | 0.150 | -0.183 |  |
| expertwritten-0184 | 0.937 | 1.000 | +0.063 |  |
| expertwritten-0192 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0196 | 0.150 | 0.150 | +0.000 |  |
| expertwritten-0198 | 0.967 | 0.950 | -0.017 |  |
