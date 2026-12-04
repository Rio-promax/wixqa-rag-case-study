# B2 盲核结果：同一份清单核对历史 + 新答案

- 清单固定在 `evidence_checklist.md`（先于 12 次新作答写入）。
- 每个「臂」= 一套完整输入；R38-B 臂 4 条（1 历史 + 3 新），R39 臂 4 条。
- 标记为真 = 该答案出现此错漏；只用于坏例诊断，不作 F / 随机性证明。

## expertwritten-0056

| 来源 | O1_omits_trash | O2_omits_upgrade_premium | O3_contradicts_free_limit | O4_omits_free_site_limit | O5_misreads_50_workspaces | O6_omits_one_plan_per_site |
|---|---|---|---|---|---|---|---|
| R38-B_historical | — | — | — | — | — | — |
| repeat_0056_B_r1.jsonl | — | — | — | — | — | — |
| repeat_0056_B_r2.jsonl | — | — | — | — | — | — |
| repeat_0056_B_r3.jsonl | — | — | — | — | — | — |

- R38-B 4 条错漏计数: {'O1_omits_trash': 0, 'O2_omits_upgrade_premium': 0, 'O3_contradicts_free_limit': 0, 'O4_omits_free_site_limit': 0, 'O5_misreads_50_workspaces': 0, 'O6_omits_one_plan_per_site': 0}
- R38-B 内部是否全同: True

| R39_historical | ✓ | — | ✓ | ✓ | — | — |
| repeat_0056_R39_r1.jsonl | — | — | — | — | — | — |
| repeat_0056_R39_r2.jsonl | — | — | — | — | — | — |
| repeat_0056_R39_r3.jsonl | — | — | — | — | — | — |

- R39 4 条错漏计数: {'O1_omits_trash': 1, 'O2_omits_upgrade_premium': 0, 'O3_contradicts_free_limit': 1, 'O4_omits_free_site_limit': 1, 'O5_misreads_50_workspaces': 0, 'O6_omits_one_plan_per_site': 0}
- R39 内部是否全同: False

### 同输入波动 / 跨输入差异
- R38-B 臂内不同错漏画像数: 1
- R39 臂内不同错漏画像数: 2
- 两臂历史答案画像是否相同: False
- 两臂各 4 条画像集合是否相同: False

## expertwritten-0181

| 来源 | P1_no_live_test_steps | P2_omits_enter_key | P3_omits_www | P4_no_warning_error_distinction | P5_omits_error_link | P6_omits_eligibility_caveat |
|---|---|---|---|---|---|---|---|
| R38-B_historical | — | ✓ | — | — | ✓ | — |
| repeat_0181_B_r1.jsonl | ✓ | — | ✓ | ✓ | ✓ | — |
| repeat_0181_B_r2.jsonl | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| repeat_0181_B_r3.jsonl | — | — | ✓ | ✓ | ✓ | — |

- R38-B 4 条错漏计数: {'P1_no_live_test_steps': 2, 'P2_omits_enter_key': 2, 'P3_omits_www': 3, 'P4_no_warning_error_distinction': 3, 'P5_omits_error_link': 4, 'P6_omits_eligibility_caveat': 0}
- R38-B 内部是否全同: False

| R39_historical | ✓ | — | ✓ | ✓ | ✓ | — |
| repeat_0181_R39_r1.jsonl | ✓ | ✓ | — | ✓ | ✓ | — |
| repeat_0181_R39_r2.jsonl | — | — | ✓ | ✓ | ✓ | — |
| repeat_0181_R39_r3.jsonl | ✓ | ✓ | ✓ | ✓ | ✓ | — |

- R39 4 条错漏计数: {'P1_no_live_test_steps': 3, 'P2_omits_enter_key': 2, 'P3_omits_www': 3, 'P4_no_warning_error_distinction': 4, 'P5_omits_error_link': 4, 'P6_omits_eligibility_caveat': 0}
- R39 内部是否全同: False

### 同输入波动 / 跨输入差异
- R38-B 臂内不同错漏画像数: 4
- R39 臂内不同错漏画像数: 4
- 两臂历史答案画像是否相同: False
- 两臂各 4 条画像集合是否相同: False

