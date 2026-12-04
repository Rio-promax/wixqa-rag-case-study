# 37 · v4.6 结构化 25K + `deep_v2_struct`（`gpt-6.1-sol`，实测 CR）

- **日期**：2026-11-28
- **等级**：L1（probe60 固定 60 题；相对 R36 含 **2 个变量**：结构化 ctx + 中性目录全览 Prompt `deep_v2_struct`，**不可拆分归因**）
- **状态**：已完成并归档；**未跑 `holdout140`**，等用户确认
- **只读基线**：`agent/agent13/agent.py` sha256 前缀 `7a850e161b98`（未改；执行版 `2615814bde24` 为运行时注入）；`data/raw/*`、`src/metrics.py`、`src/build_ctx_top5_25k.py`、`src/r36_report.py`、既有 `runs/**/*.jsonl`、既有缓存与 `DEEP_PROMPT_REPLACE` / `DEEP_V2_PROMPT_REPLACE` 均未改

## 冻结配置

| 项 | 值 |
|---|---|
| 题集 | `runs/index/probe60.jsonl`（60 题） |
| 上下文 | `data/cache/ctx_v4_6_struct_25k_p60.jsonl`（Top-10 `article_id` 与 `ctx_v4_4` 逐位一致、all_hit 52/60；Doc 1 前加 `=== Candidate Documents ===` 目录，每篇 `[Doc i] {title}\n{body}\n[/Doc i]`；移除 R36 金标 ID 泄漏；总有效字符硬封顶 ≤25,000） |
| 作答 | `gpt-6.1-sol` @ WAN，`--prompt-mode deep_v2_struct --max-tokens 1500 --escalation bypass` |
| 评委 | `gpt-6.1-sol` @ WAN，`judge_samples=3`、`g_samples=1`、**未加 `--skip-cr`（CR 实测）** |
| 构建 / 汇总 | `src/build_ctx_v4_6_struct_25k.py`（前置已完成）、`src/r37_report.py`（本轮新增） |

## 前置离线关卡（已由前置工作完成，不重做）

n=60、all_hit **52/60**、超预算 0（max 24,993）、`avg_total_chars=23,301.0`、`avg_overview_chars=596.4`、`avg_gold_chars=4,565.4`；B 类题级全文覆盖 **15/19 → 17/19**；4 项离线硬关卡全过。

## 端到端过程

- 连通性：对 `gpt-6.1-sol` 做最小 chat 探测，HTTP 200（返回 `pong`）；本机 HTTP 代理可用，清空代理反而读超时。
- 首启动误把 `--judge-base` 填成 key，9 秒即中止；空输出文件未覆盖，改名 `v4_6_struct_25k_sol_aborted_bad_judge_base.jsonl` 与 `run_aborted_bad_judge_base.log` 留痕。此后用正确参数重跑。
- 正式主 run `v4_6_struct_25k_sol.jsonl`：60/60、`err=0`、空答 0、缺评 0、**未发生失败/缺评题**，因此没有 `qids_retry.txt` / `_retry.jsonl` / `_final.jsonl`；汇总脚本直接以主 run 为最终数据。

## 结果（从 jsonl 现算，见 `paired_report.md` / `metrics.json`）

- **质检**：60/60，`err=0`、缺评=0、`truncated=0`。
- **主指标**：F **0.8526**（90% CI [0.7995, 0.8995]）/ **CR 0.8863**（[0.8387, 0.9295]）/ G **0.9627**（[0.9508, 0.9735]）；all_hit **52/60**、retrieval_recall **0.9028**。
- **成本**：平均 prompt 字符 **23,301.0**（R36 23,060.0，+241.0 / +1.0%）、平均 total token **9,827.5**（R36 8,393.2，**+1,434.3 / +17.1%**）；平均延迟 30,024.4 ms。
- 与 R36 同题集、同评委；F 几乎持平（+0.0016，CI 跨 0），**CR 显著下降 1.9pp**（−0.0192，CI [−0.0325,−0.0070] 不跨 0；幅度仍小于 n=60 的 ±0.035 分辨力），G −0.0093。

## 配对检验（90% bootstrap CI，5,000 次，seed=0）

| 对照 | ΔF | 90% CI | 判定 | ΔCR | 90% CI | 判定 |
|---|---:|---|---:|---|---|---|
| R36-v4.5 | +0.0016 | [−0.0157, +0.0176] | **无差异** | −0.0192 | [−0.0325, −0.0070] | **失败（显著下降）** |
| R35-deep_v2 | +0.0217 | [−0.0151, +0.0558] | **无差异** | n/a | 该轮 `--skip-cr` | — |
| R32-v4.4 | **+0.1152** | [+0.0646, +0.1655] | **通过** | **+0.0537** | [+0.0250, +0.0857] | **通过** |
| R30-deep | **+0.1039** | [+0.0583, +0.1517] | **通过** | n/a | 该轮 `--skip-cr` | — |
| R14-4（6.1 SOL 重评） | **+0.1324** | [+0.0743, +0.1912] | **通过** | +0.0475 | [−0.0005, +0.0990] | 无差异（下界贴 0） |
| R06-R0（6.1 SOL 重评） | **+0.2316** | [+0.1678, +0.3006] | **通过** | **+0.0912** | [+0.0263, +0.1578] | **通过** |

## 定向追踪（R35 / R36 / R37 逐题，详见 `paired_report.md` 第 3 节）

- 头部稀释退化组重点四题：`0061` R36 0.683 → R37 **0.767**（+0.083，救回但仍低于 R35 0.900）；`0034` 0.567 → **0.770**（+0.203，回到 R35 水平）；`0113` 0.400 → **0.583**（+0.183，略高于 R35 0.550）；**`0027` 0.000 → 0.000，未救回**（R35 为 0.783，且 R37 CR 从 1.000 降到 0.750）。`0198` +0.100、`0178` −0.063、`0058` −0.117。
- 长文大涨组：`0079`、`0106`、`0107` 相对 R35 分别 **+0.430 / +0.280 / +0.250**，相对 R36 为 −0.050 / +0.007 / 0.000 → **红利守住**；`0098` +0.457 vs R35 也守住。唯一明显回撤是 `0108`（R36 0.897 → R37 0.610，CR 0.800 → 0.630）。

## 决定与停止点

- **F 未显著超过 R36 / R35**，CR 相对 R36 反而显著下降，token +17.1%；按「成本–精度前沿」**不据此改胜出配置**。相对 R36 含 2 个变量（结构化 ctx + 中性 Prompt），不能把涨跌归因给其中任何一项。
- ⚠️ **同族自评风险**：作答与评委同为 `gpt-6.1-sol`（G=0.963），F/CR/G 只作同尺子内部对照；对外结论仍需异构评委复核。
- **probe60 归档完毕即停止，未跑也不得提前跑 `holdout140`**。

## 产物

`runs/37_v4_6_struct_25k_sol_p60/{NOTE.md,run.log,report.log,paired_report.md,metrics.json,v4_6_struct_25k_sol.jsonl,v4_6_struct_25k_sol_aborted_bad_judge_base.jsonl,run_aborted_bad_judge_base.log}`；离线 `data/cache/ctx_v4_6_struct_25k_p60.jsonl`；脚本 `src/build_ctx_v4_6_struct_25k.py`、`src/r37_report.py`。
