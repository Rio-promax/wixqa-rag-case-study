# 31 vs 30 逐题配对（同 deep Prompt，只叠加 JEV 上下文）

- 主 run：`runs/31_v4_3_jev_p60/jev_deep_p60_sol.jsonl`（v4.3 ctx + JEV 剪枝，deep Prompt，F×3/G×1/CR×1）
- 基线：`runs/30_v4_3_deep_prompt_p60/deep_p60_sol.jsonl`（v4.3 ctx 无 JEV，deep Prompt，F×3/G×1/--skip-cr）
- 上下文逐题字符 8,078 → 7,705（JEV 剪枝省约 4.6%）；Prompt 模式同为 deep。
- R30 的 `judge_usage` 为每次调用累加（含 skip_cr 复记），R31 为单次汇总，二者 judge token 不可直接比较。

| 指标 | 30-deep | 31-JEV+deep |
|---|---:|---:|
| Factuality | 0.7486 | 0.7317 |
| Groundedness | 0.876 | 0.8615 |
| avg prompt chars | 8078.1333 | 7704.75 |
| avg total token | 2397.2 | 2328.1 |
| truncated | 3 | 4 |

**配对 ΔF = -0.0169，90% bootstrap CI [-0.0510, +0.0132]（跨 0 → 无差异）**
涨 18 / 跌 23 / 平 19

## 逐题 ΔF

| qid | 30 F | 31 F | ΔF | 31 trunc |
|---|---:|---:|---:|:---:|
| expertwritten-0000 | 1.000 | 0.950 | -0.050 |  |
| expertwritten-0003 | 0.850 | 0.800 | -0.050 |  |
| expertwritten-0011 | 0.670 | 0.300 | -0.370 |  |
| expertwritten-0013 | 0.917 | 0.900 | -0.017 |  |
| expertwritten-0022 | 0.950 | 0.953 | +0.003 |  |
| expertwritten-0027 | 0.567 | 0.000 | -0.567 |  |
| expertwritten-0029 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0032 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0034 | 0.747 | 0.787 | +0.040 | Y |
| expertwritten-0035 | 0.500 | 0.500 | +0.000 |  |
| expertwritten-0040 | 0.670 | 0.500 | -0.170 |  |
| expertwritten-0054 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0055 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0058 | 0.250 | 0.250 | +0.000 |  |
| expertwritten-0061 | 0.733 | 0.950 | +0.217 |  |
| expertwritten-0069 | 0.987 | 1.000 | +0.013 |  |
| expertwritten-0075 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0076 | 1.000 | 0.900 | -0.100 |  |
| expertwritten-0079 | 0.540 | 0.527 | -0.013 |  |
| expertwritten-0080 | 1.000 | 0.250 | -0.750 |  |
| expertwritten-0084 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0088 | 0.650 | 0.543 | -0.107 |  |
| expertwritten-0090 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0093 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0094 | 0.947 | 0.940 | -0.007 |  |
| expertwritten-0096 | 0.850 | 0.800 | -0.050 |  |
| expertwritten-0098 | 0.257 | 0.247 | -0.010 | Y |
| expertwritten-0102 | 0.280 | 0.293 | +0.013 |  |
| expertwritten-0103 | 0.750 | 0.760 | +0.010 |  |
| expertwritten-0106 | 0.533 | 0.560 | +0.027 |  |
| expertwritten-0107 | 0.533 | 0.500 | -0.033 | Y |
| expertwritten-0108 | 0.830 | 0.813 | -0.017 |  |
| expertwritten-0110 | 0.100 | 0.200 | +0.100 |  |
| expertwritten-0113 | 0.417 | 0.400 | -0.017 |  |
| expertwritten-0117 | 0.900 | 0.907 | +0.007 |  |
| expertwritten-0119 | 0.860 | 0.887 | +0.027 |  |
| expertwritten-0122 | 0.880 | 0.950 | +0.070 |  |
| expertwritten-0126 | 0.200 | 0.100 | -0.100 |  |
| expertwritten-0132 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0133 | 0.800 | 0.900 | +0.100 |  |
| expertwritten-0134 | 1.000 | 0.940 | -0.060 |  |
| expertwritten-0140 | 0.900 | 0.900 | +0.000 |  |
| expertwritten-0147 | 0.617 | 0.770 | +0.153 |  |
| expertwritten-0148 | 0.633 | 0.900 | +0.267 |  |
| expertwritten-0149 | 0.000 | 0.000 | +0.000 |  |
| expertwritten-0150 | 0.983 | 0.900 | -0.083 |  |
| expertwritten-0153 | 0.930 | 0.923 | -0.007 |  |
| expertwritten-0164 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0167 | 1.000 | 0.950 | -0.050 |  |
| expertwritten-0168 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0170 | 0.600 | 0.880 | +0.280 |  |
| expertwritten-0173 | 0.793 | 0.867 | +0.073 |  |
| expertwritten-0176 | 0.853 | 0.817 | -0.037 | Y |
| expertwritten-0177 | 0.640 | 0.623 | -0.017 |  |
| expertwritten-0178 | 0.550 | 0.730 | +0.180 |  |
| expertwritten-0182 | 0.150 | 0.233 | +0.083 |  |
| expertwritten-0184 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0192 | 1.000 | 1.000 | +0.000 |  |
| expertwritten-0196 | 0.150 | 0.150 | +0.000 |  |
| expertwritten-0198 | 0.950 | 0.950 | +0.000 |  |
