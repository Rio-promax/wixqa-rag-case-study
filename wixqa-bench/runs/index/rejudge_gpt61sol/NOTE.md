# 6.1 SOL 历史基线重评（避免重复执行记录）

## 结论

本会话**没有新增任何评委 API 调用**。检索发现另一会话已在 2026-11-27 00:26–01:30 完成同一批历史基线的 6.1 SOL 重评与错误补齐，且其 `_final.jsonl` 均校验干净。为避免重复计费/重复运行，直接复用其产物并落盘到本任务指定的新路径。

## 已复核的干净来源

| 来源 | n | err | answer/contexts 与原文件不一致 | 评委配置 |
|---|---:|---:|---:|---|
| `27_v4_1_p60_sol_final.jsonl` | 60 | 0 | 0 | `gpt-6.1-sol`, F×3 G×1 CR×1 |
| `14_4_p60_sol_final.jsonl` | 60 | 0 | 0 | 同上 |
| `06_R0_ew200_sol_final.jsonl` | 200 | 0 | 0 | 同上 |

该批重评实际使用的 key 前缀为 `sk-a24dd…`；**不是**本任务最初指定的 `sk-cbdbc…`。模型、base URL 与采样次数与 R29–R32 一致。本会话用 `sk-cbdbc…` 做过的两次探测分别遇到 `429 gateway_concurrency_limit`（外部任务占满并发）与 `502 Upstream service temporarily unavailable`，均未产生评测数据；按“不要重复进行”的要求，未再重跑。若后续要求严格绑定 `sk-cbdbc…`，需另行全量重评。

## 本会话新建文件（均未覆盖已有 jsonl）

- `runs/27_v4_1_rank_asm_p60/v4_1_p60_sol.jsonl`
- `runs/14_A_line/step4_e2e/probe60_sol.jsonl`
- `runs/06_R0_rebaseline/r0_p60_sol.jsonl`（从干净的 200 题结果按 `runs/index/probe60.jsonl` 筛选 60 题）
- `runs/index/rejudge_gpt61sol/summary_sol.md`（现算汇总表）

## 汇总（现算自 jsonl）

| 锚点 | n | F | CR | G | err | 评委 token (in/out/total) |
|---|---:|---:|---:|---:|---:|---:|
| R27-v4.1 p60 | 60 | 0.6956 | 0.7710 | 0.8462 | 0 | 1,854,448 / 20,354 / 1,874,802 |
| 14-4 p60 | 60 | 0.7202 | 0.8388 | 0.8888 | 0 | 1,761,842 / 18,431 / 1,780,273 |
| R0 p60 | 60 | 0.6209 | 0.7952 | 0.8330 | 0 | 1,463,618 / 19,784 / 1,483,402 |

## 阶段 B（待 R32 启动）

`06_R0_ew200_sol_final.jsonl` 已是干净的 200 题结果；R32 启动时只需复制/改名为 `runs/06_R0_rebaseline/r0_ew200_sol.jsonl` 并更新汇总表，无需再调评委。
