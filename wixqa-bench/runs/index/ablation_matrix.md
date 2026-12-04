# 消融对照矩阵

由 `python src/ablation.py` 自动生成。同一行 = 一次独立运行；**只有「题号 + judge + 其余配置相同、仅一个自变量不同」的两行才构成受控对照**。

| 文件 | n | 题号 | 作答模型 | chunk | 每篇字符 | k | KB | judge | Fact | CR | Gnd | F1 | 命中 | 上下文字符 | prompt tok | 延迟 ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `00_smoke/a13_smoke.jsonl` | 1 | 0000–0000 | qwen-flash | article(旧记录) | 4000 | 10 | full | qwen-max×? | 0.750 | 1.000 | 1.000 | 0.209 | 1.000 | 22718 | 4681 | 3152 |
| `00_smoke/abl_orig200_smoke.jsonl` | 1 | 0000–0000 | qwen-flash | original | 4000 | 10 | 150 | none×? ⚠0/1 | — | — | — | 0.311 | 0.000 | 1475 | 394 | 1936 |
| `47_v4_7_qwen37_full200/answers_retry_1.jsonl` | 1 | 0020–0020 | qwen3.7-flash | article | 1000 | 10 | full | none×? ⚠0/1 | — | — | — | 0.220 | 1.000 | 6073 | 1674 | 19349 |
| `41_offline_penalty_diag/ctx_sub_0056_B.jsonl` | 1 | 0056–0056 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/1 | — | — | — | — | — | — | — | — |
| `41_offline_penalty_diag/ctx_sub_0056_R39.jsonl` | 1 | 0056–0056 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/1 | — | — | — | — | — | — | — | — |
| `41_offline_penalty_diag/ctx_sub_0181_B.jsonl` | 1 | 0181–0181 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/1 | — | — | — | — | — | — | — | — |
| `41_offline_penalty_diag/ctx_sub_0181_R39.jsonl` | 1 | 0181–0181 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/1 | — | — | — | — | — | — | — | — |
| `00_smoke/ds_smoke.jsonl` | 1 | 0000–0000 | deepseek-flash | article(旧记录) | 4000 | 10 | full | qwen-max×3 | 0.850 | 1.000 | 1.000 | 0.183 | 1.000 | 22718 | 4698 | 3540 |
| `00_smoke/one.jsonl` | 1 | 0000–0000 | qwen-flash | article(旧记录) | ? | ? | full | none×? ⚠0/1 | — | — | — | 0.244 | 1.000 | — | 1882 | 2115 |
| `41_offline_penalty_diag/repeat_0056_B_r1.jsonl` | 1 | 0056–0056 | gpt-6.1-sol | article | 1000 | 10 | full | none×? ⚠0/1 | — | — | — | 0.484 | 1.000 | 11945 | 6942 | 18863 |
| `41_offline_penalty_diag/repeat_0056_B_r2.jsonl` | 1 | 0056–0056 | gpt-6.1-sol | article | 1000 | 10 | full | none×? ⚠0/1 | — | — | — | 0.476 | 1.000 | 11945 | 6942 | 14851 |
| `41_offline_penalty_diag/repeat_0056_B_r3.jsonl` | 1 | 0056–0056 | gpt-6.1-sol | article | 1000 | 10 | full | none×? ⚠0/1 | — | — | — | 0.453 | 1.000 | 11945 | 6942 | 15829 |
| `41_offline_penalty_diag/repeat_0056_R39_r1.jsonl` | 1 | 0056–0056 | gpt-6.1-sol | article | 1000 | 10 | full | none×? ⚠0/1 | — | — | — | 0.466 | 1.000 | 12415 | 7039 | 14793 |
| `41_offline_penalty_diag/repeat_0056_R39_r2.jsonl` | 1 | 0056–0056 | gpt-6.1-sol | article | 1000 | 10 | full | none×? ⚠0/1 | — | — | — | 0.482 | 1.000 | 12415 | 7039 | 14862 |
| `41_offline_penalty_diag/repeat_0056_R39_r3.jsonl` | 1 | 0056–0056 | gpt-6.1-sol | article | 1000 | 10 | full | none×? ⚠0/1 | — | — | — | 0.456 | 1.000 | 12415 | 7039 | 16153 |
| `41_offline_penalty_diag/repeat_0181_B_r1.jsonl` | 1 | 0181–0181 | gpt-6.1-sol | article | 1000 | 10 | full | none×? ⚠0/1 | — | — | — | 0.448 | 1.000 | 13927 | 7351 | 23590 |
| `41_offline_penalty_diag/repeat_0181_B_r2.jsonl` | 1 | 0181–0181 | gpt-6.1-sol | article | 1000 | 10 | full | none×? ⚠0/1 | — | — | — | 0.422 | 1.000 | 13927 | 7351 | 20912 |
| `41_offline_penalty_diag/repeat_0181_B_r3.jsonl` | 1 | 0181–0181 | gpt-6.1-sol | article | 1000 | 10 | full | none×? ⚠0/1 | — | — | — | 0.461 | 1.000 | 13927 | 7351 | 20088 |
| `41_offline_penalty_diag/repeat_0181_R39_r1.jsonl` | 1 | 0181–0181 | gpt-6.1-sol | article | 1000 | 10 | full | none×? ⚠0/1 | — | — | — | 0.427 | 1.000 | 13927 | 7351 | 19539 |
| `41_offline_penalty_diag/repeat_0181_R39_r2.jsonl` | 1 | 0181–0181 | gpt-6.1-sol | article | 1000 | 10 | full | none×? ⚠0/1 | — | — | — | 0.444 | 1.000 | 13927 | 7351 | 20462 |
| `41_offline_penalty_diag/repeat_0181_R39_r3.jsonl` | 1 | 0181–0181 | gpt-6.1-sol | article | 1000 | 10 | full | none×? ⚠0/1 | — | — | — | 0.415 | 1.000 | 13927 | 7351 | 20645 |
| `index/rejudge_gpt61sol/retry_27.jsonl` | 1 | 0029–0029 | qwen3.7-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 | 1.000 | 1.000 | 0.750 | 0.483 | 1.000 | 3465 | 852 | 5609 |
| `07_A_bge3000/smoke.jsonl` | 1 | 0000–0000 | qwen3.7-flash | article | 4000 | 10 | full | qwen3.8-flash×1 | 1.000 | 1.000 | 1.000 | 0.166 | 1.000 | 29190 | 5878 | 11566 |
| `08_B1_h2_solo/smoke.jsonl` | 1 | 0000–0000 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×1 | 1.000 | 1.000 | 1.000 | 0.387 | 1.000 | 7731 | 1555 | 9846 |
| `11_Amerge_h2_k15/smoke.jsonl` | 1 | 0000–0000 | qwen3.7-flash | article | 1000 | 15 | full | qwen3.8-flash×1 | 1.000 | 1.000 | 1.000 | 0.208 | 1.000 | 34918 | 6970 | 13101 |
| `38_p60v2_ab/smoke1_armB.jsonl` | 1 | 0005–0005 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 | 1.000 | 1.000 | 1.000 | 0.524 | 1.000 | 21366 | 8901 | 29225 |
| `39_v4_8_anchor_struct_p60v2/smoke1_v4_8.jsonl` | 1 | 0005–0005 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 | 1.000 | 1.000 | 1.000 | 0.483 | 1.000 | 21373 | 8965 | 24292 |
| `13_hybrid_sec15k/smoke2.jsonl` | 1 | 0000–0000 | qwen3.7-flash | article | 1000 | 10 | full | none×? ⚠0/1 | — | — | — | 0.224 | 0.000 | 0 | 3160 | 11658 |
| `13_hybrid_sec15k/smoke3.jsonl` | 1 | 0000–0000 | qwen3.7-flash | article | 1000 | 10 | full | none×? ⚠0/1 | — | — | — | 0.250 | 0.000 | 0 | 3160 | 12835 |
| `00_smoke/smoke_newcfg.jsonl` | 1 | 0000–0000 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×3 | 1.000 | 1.000 | 1.000 | 0.273 | 1.000 | 8841 | 1914 | 3784 |
| `index/rejudge_gpt61sol/todo_27.jsonl` | 1 | 0029–0029 | qwen3.7-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 | 1.000 | 1.000 | — | 0.483 | 1.000 | 3465 | 852 | 5609 |
| `38_p60v2_ab/armB_v4_7_struct_retry.jsonl` | 2 | 0009–0014 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 | 1.000 | 1.000 | 1.000 | 0.386 | 1.000 | 21165 | 8862 | 20997 |
| `46_holdout80_final/smoke2_answers.jsonl` | 2 | 0171–0175 | gpt-6.1-sol | article | 1000 | 10 | full | none×? ⚠0/2 | — | — | — | 0.390 | 1.000 | 20703 | 8750 | 21066 |
| `47_v4_7_qwen37_full200/smoke2_answers.jsonl` | 2 | 0000–0191 | qwen3.7-flash | article | 1000 | 10 | full | none×? ⚠0/2 | — | — | — | 0.348 | 1.000 | 18740 | 4339 | 12969 |
| `45_hetero_rejudge_qwen38_120/smoke2_input.jsonl` | 2 | 0027–0144 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.108 | 0.875 | 0.985 | 0.168 | 0.500 | 21226 | 8946 | 75058 |
| `45_hetero_rejudge_qwen38_120/smoke2_qwen38.jsonl` | 2 | 0027–0144 | gpt-6.1-sol | article | 1000 | 10 | full | qwen3.8-flash×3 | 0.500 | 0.875 | 0.950 | 0.168 | 0.500 | 21226 | 8946 | 75058 |
| `46_holdout80_final/smoke2_qwen38.jsonl` | 2 | 0171–0175 | gpt-6.1-sol | article | 1000 | 10 | full | qwen3.8-flash×3 | 0.550 | 1.000 | 1.000 | 0.390 | 1.000 | 20703 | 8750 | 21066 |
| `47_v4_7_qwen37_full200/smoke2_qwen38.jsonl` | 2 | 0000–0191 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×3 | 0.992 | 1.000 | 0.975 | 0.348 | 1.000 | 18740 | 4339 | 12969 |
| `13_hybrid_sec15k/smoke4.jsonl` | 2 | 0000–0001 | qwen3.7-flash | article | 1000 | 10 | full | none×? ⚠0/2 | — | — | — | 0.317 | 1.000 | 8696 | 1892 | 16933 |
| `00_smoke/ab_v3_A_smoke3.jsonl` | 3 | 0000–0011 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×1 | 0.533 | 1.000 | 0.783 | 0.237 | 0.333 | 9152 | 1996 | 7177 |
| `14_A_line/step5_d2q/regress_scores.jsonl` | 3 | 0001–0002 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/3 | — | — | — | — | — | — | — | — |
| `13_hybrid_sec15k/smoke.jsonl` | 3 | 0000–0002 | qwen3.7-flash | article | 1000 | 10 | full | none×? ⚠0/3 | — | — | — | 0.312 | 0.667 | 1614 | 1455 | 11502 |
| `12_CA_offline/smoke_ca1.jsonl` | 3 | 0000–0002 | qwen3.7-flash | article | 1000 | 15 | full | none×? ⚠0/3 | — | — | — | 0.329 | 1.000 | 9349 | 2102 | 12068 |
| `12_CA_offline/smoke_ca1n.jsonl` | 3 | 0000–0002 | qwen3.7-flash | article | 1000 | 15 | full | none×? ⚠0/3 | — | — | — | 0.313 | 1.000 | 8304 | 1853 | 11700 |
| `12_CA_offline/smoke_hybrid.jsonl` | 3 | 0001–0002 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/3 | — | — | — | — | — | — | — | — |
| `14_A_line/step5_d2q/smoke_scores.jsonl` | 3 | 0001–0002 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/3 | — | — | — | — | — | — | — | — |
| `12_CA_offline/smoke_cache.jsonl` | 4 | 0001–0003 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/4 | — | — | — | — | — | — | — | — |
| `index/rejudge_gpt61sol/retry2_14_4_p60_sol.jsonl` | 6 | 0035–0069 | qwen3.7-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.663 | 0.750 | 0.873 | 0.400 | 0.667 | 14006 | 3010 | 13582 |
| `index/rejudge_gpt61sol/todo2_14_4_p60_sol.jsonl` | 6 | 0035–0069 | qwen3.7-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 ⚠0/6 | — | — | — | 0.400 | 0.667 | 14006 | 3010 | 13582 |
| `46_holdout80_final/holdout80_answers_retry.jsonl` | 7 | 0041–0172 | gpt-6.1-sol | article | 1000 | 10 | full | none×? ⚠0/7 | — | — | — | 0.366 | 1.000 | 20624 | 8854 | 25223 |
| `38_v4_7_smoke9/v4_7_smoke9.jsonl` | 9 | 0027–0079 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 ⚠0/9 | — | — | — | 0.000 | 0.778 | 18801 | 0 | 8514 |
| `38_v4_7_smoke9/v4_7_smoke9_r2.jsonl` | 9 | 0027–0079 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.854 | 0.857 | 1.000 | 0.395 | 0.778 | 18801 | 8294 | 19745 |
| `34_badcase10_deepv2_b1/ctx_b1_qwen38_10q.jsonl` | 10 | 0027–0003 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/10 | — | — | — | — | — | — | — | — |
| `34_badcase10_deepv2_b1/qwen38_b1_deepv2_10q.jsonl` | 10 | 0027–0003 | qwen3.8-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.820 | — | 0.805 | 0.385 | 0.900 | 9839 | 2406 | 8790 |
| `34_badcase10_deepv2_b1/sol_deepv2_10q.jsonl` | 10 | 0027–0003 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.875 | — | 0.996 | 0.409 | 0.900 | 11439 | 3050 | 13454 |
| `08_B1_h2_solo/b1_ew200.jsonl` | 11 | 0000–0010 | qwen3.7-flash | article | 1000 | 10 | full | none×? ⚠0/11 | — | — | — | — | — | 6023 | 1327 | 9965 |
| `03_model_compare/a13_20q.jsonl` | 20 | 0000–0019 | qwen-flash | article(旧记录) | 4000 | 10 | full | qwen-max×? | 0.815 | 0.938 | 0.863 | 0.455 | 0.650 | 20114 | 4263 | 3344 |
| `03_model_compare/a13_20q_b.jsonl` | 20 | 0020–0039 | qwen-flash | article(旧记录) | 4000 | 10 | full | qwen-max×3 | 0.810 | 0.895 | 0.788 | 0.413 | 0.750 | 19980 | 4224 | 3693 |
| `03_model_compare/a13_20q_ds.jsonl` | 20 | 0000–0019 | deepseek-flash | article(旧记录) | 4000 | 10 | full | qwen-max×3 | 0.836 | 0.943 | 0.941 | 0.468 | 0.650 | 20114 | 4295 | 3573 |
| `03_model_compare/a13_20q_k15.jsonl` | 20 | 0000–0019 | qwen-flash | article(旧记录) | 4000 | 15 | full | qwen-max×? | 0.840 | 0.970 | 0.805 | 0.444 | 0.650 | 30574 | 6436 | 3815 |
| `03_model_compare/a13_20q_qw.jsonl` | 20 | 0000–0019 | qwen-flash | article(旧记录) | 4000 | 10 | full | qwen-max×3 | 0.772 | 0.938 | 0.821 | 0.449 | 0.650 | 20114 | 4263 | 4435 |
| `02_ablation/abl_doc1000.jsonl` | 20 | 0000–0019 | qwen-flash | article | 1000 | 10 | full | qwen-flash×1 | 0.880 | 0.870 | 0.835 | 0.436 | 0.650 | 8375 | 1812 | 3531 |
| `02_ablation/abl_doc200.jsonl` | 20 | 0000–0019 | qwen-flash | article | 200 | 10 | full | qwen-flash×1 | 0.780 | 0.395 | 0.615 | 0.402 | 0.650 | 1967 | 495 | 2792 |
| `02_ablation/abl_doc4000.jsonl` | 20 | 0000–0019 | qwen-flash | article | 4000 | 10 | full | qwen-flash×1 | 0.882 | 0.945 | 0.885 | 0.455 | 0.650 | 20114 | 4263 | 4101 |
| `04_new_config_20q/newcfg_20q.jsonl` | 20 | 0000–0019 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×3 | 0.756 | 0.790 | 0.900 | 0.461 | 0.650 | 8375 | 1835 | 3638 |
| `19_R0_gpt6_20q/r0_gpt6_20q.jsonl` | 20 | 0000–0019 | gpt-6-luna | article | 4000 | 10 | full | gpt-6.1-terra×3 | 0.751 | 0.878 | 0.987 | 0.422 | 0.650 | 20114 | 4173 | 7661 |
| `36_v4_5_top5_25k_sol_p60/v4_5_top5_25k_retry25.jsonl` | 25 | 0093–0164 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.843 | 0.850 | 0.990 | 0.417 | 0.880 | 22560 | 8821 | 22451 |
| `index/rejudge_gpt61sol/retry_14_4_p60_sol.jsonl` | 50 | 0035–0198 | qwen3.7-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 ⚠44/50 | — | — | — | 0.454 | 0.720 | 13919 | 2993 | 12346 |
| `index/rejudge_gpt61sol/todo_14_4_p60_sol.jsonl` | 50 | 0035–0198 | qwen3.7-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 ⚠6/50 | — | — | — | 0.454 | 0.720 | 13919 | 2993 | 12346 |
| `index/rejudge_gpt61sol/06_R0_p60_sol_final.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 4000 | 10 | full | gpt-6.1-sol×3 | 0.621 | 0.795 | 0.833 | 0.438 | 0.617 | 20860 | 4481 | 11775 |
| `index/rejudge_gpt61sol/14_4_p60_sol.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 ⚠16/60 | — | — | — | 0.454 | 0.733 | 14019 | 3009 | 12508 |
| `index/rejudge_gpt61sol/14_4_p60_sol_final.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.720 | 0.839 | 0.889 | 0.454 | 0.733 | 14019 | 3009 | 12508 |
| `index/rejudge_gpt61sol/27_v4_1_p60_sol.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.696 | 0.771 | 0.848 | 0.447 | 0.833 | 8059 | 1852 | 6699 |
| `index/rejudge_gpt61sol/27_v4_1_p60_sol_final.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.696 | 0.771 | 0.846 | 0.447 | 0.833 | 8059 | 1852 | 6699 |
| `11_Amerge_h2_k15/a_merge_probe60.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 15 | full | qwen3.8-flash×3 | 0.702 | 0.751 | 0.898 | 0.430 | 0.767 | 22820 | 4827 | 13515 |
| `22_ab_v3_A_p60/ab_v3_A_p60.jsonl` | 60 | 0000–0198 | Qwen/Qwen3.8-27B | article | 1000 | 10 | full | deepseek-ai/DeepSeek-V4-Pro×1 ⚠28/60 | — | — | — | 0.464 | 0.733 | 8426 | 1884 | 32664 |
| `24_ab_v3_A_p60/ab_v3_A_p60.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×1 | 0.779 | 0.807 | 0.906 | 0.458 | 0.733 | 8426 | 1884 | 6678 |
| `23_ab_v3_B_p60/ab_v3_B_p60.jsonl` | 60 | 0000–0198 | Qwen/Qwen3.8-27B | article | 1000 | 10 | full | deepseek-ai/DeepSeek-V4-Pro×1 ⚠0/60 | — | — | — | 0.372 | 0.733 | 7963 | 1466 | 33518 |
| `25_ab_v3_B_p60/ab_v3_B_p60.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×1 | 0.717 | 0.778 | 0.876 | 0.440 | 0.733 | 7963 | 1758 | 6575 |
| `38_p60v2_ab/armA_v4_4_deepv2.jsonl` | 60 | 0005–0199 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.876 | 0.866 | 0.988 | 0.437 | 0.867 | 11237 | 6731 | 29770 |
| `38_p60v2_ab/armB_v4_7_struct.jsonl` | 60 | 0005–0199 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.873 | 0.912 | 0.982 | 0.398 | 0.867 | 18160 | 7973 | 40590 |
| `38_p60v2_ab/armB_v4_7_struct_final.jsonl` | 60 | 0005–0199 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.906 | 0.912 | 0.983 | 0.411 | 0.867 | 18160 | 8268 | 40722 |
| `08_B1_h2_solo/b1_probe60.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×3 | 0.582 | 0.564 | 0.852 | 0.419 | 0.683 | 5728 | 1265 | 10074 |
| `09_B2_h2_nb1/b2_probe60.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×3 | 0.651 | 0.713 | 0.873 | 0.433 | 0.683 | 13337 | 2844 | 13581 |
| `10_B3_h2_k15/b3_probe60.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 15 | full | qwen3.8-flash×3 | 0.692 | 0.748 | 0.874 | 0.423 | 0.767 | 20080 | 4236 | 11353 |
| `12_CA_offline/ca1_k15_nonorm.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 15 | full | qwen3.8-flash×3 | 0.669 | 0.698 | 0.882 | 0.417 | 0.700 | 8742 | 1946 | 10982 |
| `12_CA_offline/ca1_k15_nonorm.partial.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 15 | full | qwen3.8-flash×3 ⚠22/60 | — | — | — | 0.417 | 0.700 | 8742 | 1946 | 10982 |
| `12_CA_offline/ca1_k15_norm.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 15 | full | qwen3.8-flash×3 | 0.600 | 0.585 | 0.844 | 0.412 | 0.783 | 9421 | 2085 | 11153 |
| `44_anchor_preserve_p60v2/candidate.jsonl` | 60 | 0005–0199 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/60 | — | — | — | — | — | — | — | — |
| `13_hybrid_sec15k/ctx.jsonl` | 60 | 0000–0198 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/60 | — | — | — | — | — | — | — | — |
| `14_A_line/step4_e2e/ctx.jsonl` | 60 | 0000–0198 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/60 | — | — | — | — | — | — | — | — |
| `30_v4_3_deep_prompt_p60/deep_p60_sol.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.749 | — | 0.876 | 0.417 | 0.850 | 8078 | 1914 | 7474 |
| `31_v4_3_jev_p60/jev_deep_p60_sol.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.732 | 0.779 | 0.861 | 0.416 | 0.850 | 7705 | 1830 | 8236 |
| `33_v5_sol_direct_p60/jev_routing_p60.jsonl` | 60 | 0000–0198 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/60 | — | — | — | — | — | — | — | — |
| `13_hybrid_sec15k/probe60.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×3 | 0.740 | 0.842 | 0.885 | 0.442 | 0.667 | 13823 | 2974 | 12180 |
| `14_A_line/step4_e2e/probe60.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×3 | 0.794 | 0.826 | 0.927 | 0.454 | 0.733 | 14019 | 3009 | 12508 |
| `index/probe60.jsonl` | 60 | 0000–0198 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/60 | — | — | — | — | — | — | — | — |
| `14_A_line/step4_e2e/probe60_sol.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.720 | 0.839 | 0.889 | 0.454 | 0.733 | 14019 | 3009 | 12508 |
| `index/probe60_stratified_deprecated.jsonl` | 60 | 0001–0196 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/60 | — | — | — | — | — | — | — | — |
| `index/probe60_v2.jsonl` | 60 | 0005–0199 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/60 | — | — | — | — | — | — | — | — |
| `06_R0_rebaseline/r0_p60_sol.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 4000 | 10 | full | gpt-6.1-sol×3 | 0.621 | 0.795 | 0.833 | 0.438 | 0.617 | 20860 | 4481 | 11775 |
| `45_hetero_rejudge_qwen38_120/r37_p60_qwen38.jsonl` | 60 | 0000–0198 | gpt-6.1-sol | article | 1000 | 10 | full | qwen3.8-flash×3 | 0.911 | 0.886 | 0.977 | 0.413 | 0.867 | 23301 | 9331 | 30024 |
| `45_hetero_rejudge_qwen38_120/r38b_p60v2_qwen38.jsonl` | 60 | 0005–0199 | gpt-6.1-sol | article | 1000 | 10 | full | qwen3.8-flash×3 | 0.962 | 0.912 | 0.981 | 0.411 | 0.867 | 18160 | 8268 | 40722 |
| `27_v4_1_rank_asm_p60/v4_1_p60_s3.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×3 | 0.777 | 0.820 | 0.880 | 0.447 | 0.833 | 8059 | 1852 | 6699 |
| `27_v4_1_rank_asm_p60/v4_1_p60_sol.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.696 | 0.771 | 0.846 | 0.447 | 0.833 | 8059 | 1852 | 6699 |
| `28_v4_2_slice_p60/v4_2_p60_s3.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×3 | 0.776 | 0.812 | 0.905 | 0.454 | 0.817 | 8070 | 1855 | 6547 |
| `29_v4_3_p60/v4_3_p60_sol.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 ⚠0/60 | — | — | — | 0.000 | 0.850 | 8078 | 0 | 11520 |
| `29_v4_3_p60/v4_3_p60_sol_r2.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.693 | 0.787 | 0.837 | 0.450 | 0.850 | 8078 | 1856 | 6349 |
| `32_v4_4_p60/v4_4_deep_mt1500_sol.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.737 | 0.833 | 0.877 | 0.406 | 0.867 | 11271 | 2593 | 8152 |
| `36_v4_5_top5_25k_sol_p60/v4_5_top5_25k_sol_deepv2.jsonl` | 60 | 0000–0198 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.500 | 0.906 | 0.959 | 0.243 | 0.867 | 23060 | 4250 | 78321 |
| `36_v4_5_top5_25k_sol_p60/v4_5_top5_25k_sol_deepv2_final.jsonl` | 60 | 0000–0198 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.851 | 0.905 | 0.972 | 0.417 | 0.867 | 23060 | 7925 | 63842 |
| `37_v4_6_struct_25k_sol_p60/v4_6_struct_25k_sol.jsonl` | 60 | 0000–0198 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.853 | 0.886 | 0.963 | 0.413 | 0.867 | 23301 | 9331 | 30024 |
| `39_v4_8_anchor_struct_p60v2/v4_8_anchor_struct.jsonl` | 60 | 0005–0199 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.898 | 0.927 | 0.992 | 0.414 | 0.867 | 18109 | 8255 | 18544 |
| `26_v4_p60/v4_p60.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×1 | 0.732 | 0.733 | 0.882 | 0.445 | 0.800 | 7263 | 1659 | 7109 |
| `26_v4_p60/v4_p60_cap1merge.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×1 | 0.738 | 0.758 | 0.912 | 0.436 | 0.817 | 7982 | 1827 | 7941 |
| `26_v4_p60/v4_p60_cap2.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×1 | 0.693 | 0.754 | 0.891 | 0.427 | 0.783 | 7194 | 1643 | 7872 |
| `26_v4_p60/v4_p60_depth7.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×1 | 0.723 | 0.755 | 0.924 | 0.433 | 0.733 | 7248 | 1644 | 7879 |
| `26_v4_p60/v4_p60_depth7b.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×1 | 0.707 | 0.771 | 0.911 | 0.436 | 0.733 | 7431 | 1692 | 7800 |
| `26_v4_p60/v4_p60_final.jsonl` | 60 | 0000–0198 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×1 | 0.722 | 0.756 | 0.894 | 0.423 | 0.817 | 8015 | 1833 | 8057 |
| `33_v5_sol_direct_p60/v5_sol_deep_mt1500.jsonl` | 60 | 0000–0198 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.747 | — | 0.984 | 0.450 | 0.867 | 11271 | 3305 | 12233 |
| `35_v5_sol_deepv2_p60/v5_sol_deepv2_mt1500.jsonl` | 60 | 0000–0198 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 ⚠59/60 | — | — | — | 0.426 | 0.867 | 11271 | 6382 | 16451 |
| `35_v5_sol_deepv2_p60/v5_sol_deepv2_mt1500_final.jsonl` | 60 | 0000–0198 | gpt-6.1-sol | article | 1000 | 10 | full | gpt-6.1-sol×3 | 0.831 | — | 0.989 | 0.426 | 0.867 | 11271 | 6382 | 16451 |
| `index/holdout80.jsonl` | 80 | 0001–0191 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/80 | — | — | — | — | — | — | — | — |
| `46_holdout80_final/holdout80_answers.jsonl` | 80 | 0001–0191 | gpt-6.1-sol | article | 1000 | 10 | full | none×? ⚠0/80 | — | — | — | 0.398 | 0.850 | 18240 | 7503 | 27232 |
| `46_holdout80_final/holdout80_answers_final.jsonl` | 80 | 0001–0191 | gpt-6.1-sol | article | 1000 | 10 | full | none×? ⚠0/80 | — | — | — | 0.430 | 0.850 | 18240 | 8278 | 27858 |
| `46_holdout80_final/holdout80_qwen38.jsonl` | 80 | 0001–0191 | gpt-6.1-sol | article | 1000 | 10 | full | qwen3.8-flash×3 | 0.924 | 0.949 | 0.994 | 0.430 | 0.850 | 18240 | 8278 | 27858 |
| `46_holdout80_final/jev_armC_holdout80.jsonl` | 80 | 0171–0191 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/80 | — | — | — | — | — | — | — | — |
| `42_jev_routing_v2_120/jev_armC_pre_120.jsonl` | 120 | 0000–0199 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/120 | — | — | — | — | — | — | — | — |
| `42_jev_routing_v2_120/jev_armP_post_120.jsonl` | 120 | 0000–0199 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/120 | — | — | — | — | — | — | — | — |
| `42_jev_routing_v2_120/jev_armS_post_top5_120.jsonl` | 120 | 0000–0199 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/120 | — | — | — | — | — | — | — | — |
| `43_post_verifier_jev_vs_llm_120/jev_post_v2_120.jsonl` | 120 | 0000–0199 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/120 | — | — | — | — | — | — | — | — |
| `43_post_verifier_jev_vs_llm_120/llm_post_verifier_120.jsonl` | 120 | 0000–0199 | deepseek-ai/DeepSeek-V4.1-Flash | article(旧记录) | ? | ? | full | none×? ⚠0/120 | — | — | — | — | — | — | 5226 | — |
| `index/rejudge_gpt61sol/retry_06_R0_ew200_sol.jsonl` | 191 | 0003–0199 | qwen3.7-flash | article | 4000 | 10 | full | gpt-6.1-sol×3 | 0.709 | 0.847 | 0.851 | 0.447 | 0.681 | 20330 | 4387 | 11579 |
| `index/rejudge_gpt61sol/todo_06_R0_ew200_sol.jsonl` | 191 | 0003–0199 | qwen3.7-flash | article | 4000 | 10 | full | gpt-6.1-sol×3 ⚠8/191 | — | — | — | 0.447 | 0.681 | 20330 | 4387 | 11579 |
| `index/rejudge_gpt61sol/06_R0_ew200_sol.jsonl` | 200 | 0000–0199 | qwen3.7-flash | article | 4000 | 10 | full | gpt-6.1-sol×3 ⚠17/200 | — | — | — | 0.449 | 0.685 | 20361 | 4393 | 11563 |
| `index/rejudge_gpt61sol/06_R0_ew200_sol_final.jsonl` | 200 | 0000–0199 | qwen3.7-flash | article | 4000 | 10 | full | gpt-6.1-sol×3 | 0.712 | 0.850 | 0.853 | 0.449 | 0.685 | 20361 | 4393 | 11563 |
| `01_baseline_ew200/a13_ew200.jsonl` | 200 | 0000–0199 | qwen-flash | article(旧记录) | 4000 | 10 | full | qwen-max×3 | 0.816 | 0.888 | 0.834 | 0.405 | 0.685 | 20361 | 4345 | 3913 |
| `07_A_bge3000/a_ew200.jsonl` | 200 | 0000–0199 | qwen3.7-flash | article | 4000 | 10 | full | qwen3.8-flash×3 | 0.783 | 0.831 | 0.882 | 0.443 | 0.660 | 19163 | 4134 | 10985 |
| `47_v4_7_qwen37_full200/answers_final.jsonl` | 200 | 0000–0199 | qwen3.7-flash | article | 1000 | 10 | full | none×? ⚠0/200 | — | — | — | 0.355 | 0.860 | 18416 | 4340 | 242583 |
| `47_v4_7_qwen37_full200/answers_full200.jsonl` | 200 | 0000–0199 | qwen3.7-flash | article | 1000 | 10 | full | none×? ⚠0/200 | — | — | — | 0.354 | 0.860 | 18416 | 4331 | 242686 |
| `12_CA_offline/hybrid_scores.jsonl` | 200 | 0001–0198 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/200 | — | — | — | — | — | — | — | — |
| `06_R0_rebaseline/r0_ew200.jsonl` | 200 | 0000–0199 | qwen3.7-flash | article | 4000 | 10 | full | qwen3.8-flash×3 | 0.794 | 0.867 | 0.909 | 0.449 | 0.685 | 20361 | 4393 | 11563 |
| `20_R0_gpt6_full200/r0_gpt6_full200.jsonl` | 200 | 0000–0199 | gpt-6-luna | article | 4000 | 10 | full | gpt-6-sol×3 | 0.729 | 0.834 | 0.907 | 0.434 | 0.685 | 20361 | 4256 | 7934 |
| `12_CA_offline/rerank_cache.jsonl` | 200 | 0002–0189 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/200 | — | — | — | — | — | — | — | — |
| `12_CA_offline/rerank_cache_d300.jsonl` | 200 | 0001–0181 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/200 | — | — | — | — | — | — | — | — |
| `14_A_line/step3_model/rerank_scores.jsonl` | 200 | 0001–0199 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/200 | — | — | — | — | — | — | — | — |
| `14_A_line/step5_d2q/rerank_scores.jsonl` | 200 | 0001–0199 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/200 | — | — | — | — | — | — | — | — |
| `14_A_line/step3_model/rerank_scores_bgerr.jsonl` | 200 | 0001–0199 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/200 | — | — | — | — | — | — | — | — |
| `14_A_line/step5_d2q/rerank_scores_rq.jsonl` | 200 | 0001–0199 | ? | article(旧记录) | ? | ? | full | none×? ⚠0/200 | — | — | — | — | — | — | — | — |
| `47_v4_7_qwen37_full200/scores_qwen38.jsonl` | 200 | 0000–0199 | qwen3.7-flash | article | 1000 | 10 | full | qwen3.8-flash×3 | 0.914 | 0.934 | 0.915 | 0.355 | 0.860 | 18416 | 4340 | 242583 |
| `17_subagent_terms/terms.jsonl` | 200 | 0000–0199 | deepseek-ai/DeepSeek-V4.1-Flash | article(旧记录) | ? | ? | full | none×? ⚠0/200 | — | — | — | — | — | — | 373 | — |

## 自动识别的受控对照

- **题 0029–0029（n=1）**，judge=gpt-6.1-sol×3，KB=full：变化轴 无（config 里没有可区分的字段，差异见各自 NOTE），文件 `index/rejudge_gpt61sol/retry_27.jsonl`, `index/rejudge_gpt61sol/todo_27.jsonl`
  - `index/rejudge_gpt61sol/retry_27.jsonl`：Fact 1.000，上下文 3465 字符 / 852 token，检索命中 1.000
  - `index/rejudge_gpt61sol/todo_27.jsonl`：Fact 1.000，上下文 3465 字符 / 852 token，检索命中 1.000
- **题 0000–0000（n=1）**，judge=qwen3.8-flash×1，KB=full：变化轴 {'doc': ['1000', '4000'], 'k': ['10', '15']}，文件 `07_A_bge3000/smoke.jsonl`, `08_B1_h2_solo/smoke.jsonl`, `11_Amerge_h2_k15/smoke.jsonl`
  - `07_A_bge3000/smoke.jsonl`：Fact 1.000，上下文 29190 字符 / 5878 token，检索命中 1.000
  - `08_B1_h2_solo/smoke.jsonl`：Fact 1.000，上下文 7731 字符 / 1555 token，检索命中 1.000
  - `11_Amerge_h2_k15/smoke.jsonl`：Fact 1.000，上下文 34918 字符 / 6970 token，检索命中 1.000
- **题 0005–0005（n=1）**，judge=gpt-6.1-sol×3，KB=full：变化轴 {'ctx': ['ctx_v4_7_compact_struct_p60v2.jsonl', 'ctx_v4_8_anchor_struct_p60v2.jsonl']}，文件 `38_p60v2_ab/smoke1_armB.jsonl`, `39_v4_8_anchor_struct_p60v2/smoke1_v4_8.jsonl`
  - `38_p60v2_ab/smoke1_armB.jsonl`：Fact 1.000，上下文 21366 字符 / 8901 token，检索命中 1.000
  - `39_v4_8_anchor_struct_p60v2/smoke1_v4_8.jsonl`：Fact 1.000，上下文 21373 字符 / 8965 token，检索命中 1.000
- **题 0027–0003（n=10）**，judge=gpt-6.1-sol×3，KB=full：变化轴 {'model': ['gpt-6.1-sol', 'qwen3.8-flash'], 'ctx': ['ctx_b1_qwen38_10q.jsonl', 'ctx_v4_4_p60.jsonl']}，文件 `34_badcase10_deepv2_b1/qwen38_b1_deepv2_10q.jsonl`, `34_badcase10_deepv2_b1/sol_deepv2_10q.jsonl`
  - `34_badcase10_deepv2_b1/qwen38_b1_deepv2_10q.jsonl`：Fact 0.820，上下文 9839 字符 / 2406 token，检索命中 0.900
  - `34_badcase10_deepv2_b1/sol_deepv2_10q.jsonl`：Fact 0.875，上下文 11439 字符 / 3050 token，检索命中 0.900
- **题 0000–0019（n=20）**，judge=qwen-max×?，KB=full：变化轴 {'k': ['10', '15']}，文件 `03_model_compare/a13_20q.jsonl`, `03_model_compare/a13_20q_k15.jsonl`
  - `03_model_compare/a13_20q.jsonl`：Fact 0.815，上下文 20114 字符 / 4263 token，检索命中 0.650
  - `03_model_compare/a13_20q_k15.jsonl`：Fact 0.840，上下文 30574 字符 / 6436 token，检索命中 0.650
- **题 0000–0019（n=20）**，judge=qwen-max×3，KB=full：变化轴 {'model': ['deepseek-flash', 'qwen-flash']}，文件 `03_model_compare/a13_20q_ds.jsonl`, `03_model_compare/a13_20q_qw.jsonl`
  - `03_model_compare/a13_20q_ds.jsonl`：Fact 0.836，上下文 20114 字符 / 4295 token，检索命中 0.650
  - `03_model_compare/a13_20q_qw.jsonl`：Fact 0.772，上下文 20114 字符 / 4263 token，检索命中 0.650
- **题 0000–0019（n=20）**，judge=qwen-flash×1，KB=full：变化轴 {'doc': ['1000', '200', '4000']}，文件 `02_ablation/abl_doc1000.jsonl`, `02_ablation/abl_doc200.jsonl`, `02_ablation/abl_doc4000.jsonl`
  - `02_ablation/abl_doc1000.jsonl`：Fact 0.880，上下文 8375 字符 / 1812 token，检索命中 0.650
  - `02_ablation/abl_doc200.jsonl`：Fact 0.780，上下文 1967 字符 / 495 token，检索命中 0.650
  - `02_ablation/abl_doc4000.jsonl`：Fact 0.882，上下文 20114 字符 / 4263 token，检索命中 0.650
- **题 0000–0198（n=60）**，judge=qwen3.8-flash×1，KB=full：变化轴 {'ctx': ['ctx_v4_p60.jsonl', '—']}，文件 `24_ab_v3_A_p60/ab_v3_A_p60.jsonl`, `25_ab_v3_B_p60/ab_v3_B_p60.jsonl`, `26_v4_p60/v4_p60.jsonl`, `26_v4_p60/v4_p60_cap1merge.jsonl`, `26_v4_p60/v4_p60_cap2.jsonl`, `26_v4_p60/v4_p60_depth7.jsonl`, `26_v4_p60/v4_p60_depth7b.jsonl`, `26_v4_p60/v4_p60_final.jsonl`
  - `24_ab_v3_A_p60/ab_v3_A_p60.jsonl`：Fact 0.779，上下文 8426 字符 / 1884 token，检索命中 0.733
  - `25_ab_v3_B_p60/ab_v3_B_p60.jsonl`：Fact 0.717，上下文 7963 字符 / 1758 token，检索命中 0.733
  - `26_v4_p60/v4_p60.jsonl`：Fact 0.732，上下文 7263 字符 / 1659 token，检索命中 0.800
  - `26_v4_p60/v4_p60_cap1merge.jsonl`：Fact 0.738，上下文 7982 字符 / 1827 token，检索命中 0.817
  - `26_v4_p60/v4_p60_cap2.jsonl`：Fact 0.693，上下文 7194 字符 / 1643 token，检索命中 0.783
  - `26_v4_p60/v4_p60_depth7.jsonl`：Fact 0.723，上下文 7248 字符 / 1644 token，检索命中 0.733
  - `26_v4_p60/v4_p60_depth7b.jsonl`：Fact 0.707，上下文 7431 字符 / 1692 token，检索命中 0.733
  - `26_v4_p60/v4_p60_final.jsonl`：Fact 0.722，上下文 8015 字符 / 1833 token，检索命中 0.817
- **题 0005–0199（n=60）**，judge=gpt-6.1-sol×3，KB=full：变化轴 {'ctx': ['ctx_v4_4_p60v2.jsonl', 'ctx_v4_7_compact_struct_p60v2.jsonl', 'ctx_v4_8_anchor_struct_p60v2.jsonl']}，文件 `38_p60v2_ab/armA_v4_4_deepv2.jsonl`, `38_p60v2_ab/armB_v4_7_struct.jsonl`, `38_p60v2_ab/armB_v4_7_struct_final.jsonl`, `39_v4_8_anchor_struct_p60v2/v4_8_anchor_struct.jsonl`
  - `38_p60v2_ab/armA_v4_4_deepv2.jsonl`：Fact 0.876，上下文 11237 字符 / 6731 token，检索命中 0.867
  - `38_p60v2_ab/armB_v4_7_struct.jsonl`：Fact 0.873，上下文 18160 字符 / 7973 token，检索命中 0.867
  - `38_p60v2_ab/armB_v4_7_struct_final.jsonl`：Fact 0.906，上下文 18160 字符 / 8268 token，检索命中 0.867
  - `39_v4_8_anchor_struct_p60v2/v4_8_anchor_struct.jsonl`：Fact 0.898，上下文 18109 字符 / 8255 token，检索命中 0.867
- **题 0000–0199（n=200）**，judge=qwen3.8-flash×3，KB=full：变化轴 {'doc': ['1000', '4000'], 'ctx': ['ctx_v4_7_compact_struct_full200.jsonl', '—']}，文件 `07_A_bge3000/a_ew200.jsonl`, `06_R0_rebaseline/r0_ew200.jsonl`, `47_v4_7_qwen37_full200/scores_qwen38.jsonl`
  - `07_A_bge3000/a_ew200.jsonl`：Fact 0.783，上下文 19163 字符 / 4134 token，检索命中 0.660
  - `06_R0_rebaseline/r0_ew200.jsonl`：Fact 0.794，上下文 20361 字符 / 4393 token，检索命中 0.685
  - `47_v4_7_qwen37_full200/scores_qwen38.jsonl`：Fact 0.914，上下文 18416 字符 / 4340 token，检索命中 0.860

## 说明

- `chunk=original` 行若 `KB≠full`，是**有限语料的链路验证**，不能与全量行比较绝对分数。
- 早期记录没有 `chunk_mode` 字段，一律按 `article` 处理。
- `judge` 列带 `⚠k/n` 的是**评审不全**的 run（中途欠费/报错），F/CR/G 显示为 `—`；它的命中与字符仍有效，但不得参与分数对照。
- 离线检索消融（BM25 / dense / RRF × k=3/5/10/15）不产生 jsonl，矩阵在 `data/cache/retr_scores.npz`，用 `np.load` 读。
- **LangGraph/LangChain 不提供这张表**；它来自 CLI 自变量 + 逐题 jsonl + 本脚本聚合。
