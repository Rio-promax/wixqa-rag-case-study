# 38 · R38 新 60 题双臂对照（Arm A v4.4 vs Arm B v4.7 紧凑结构化）

- **日期**：2026-11-29
- **等级**：L1（全新 60 题 `probe60_v2`，与 `probe60` 零重叠；同题集、同尺子、双臂配对）
- **状态**：已完成并归档；**剩余 80 题严格保留，未开跑**
- **只读基线**：`agent/agent13/agent.py` sha256 前缀 `7a850e161b98`（未改）；`data/raw/*`、`src/metrics.py`、既有 `runs/**/*.jsonl`、旧缓存、`DEEP_V2_PROMPT_REPLACE` 均未改

## 阶段 0：新题集

- 从 `data/raw/wixqa_expertwritten.jsonl` 200 题剔除 `runs/index/probe60.jsonl` 已用 60 题，剩余 140 题按 `idx` 升序用 `random.Random(20261128).sample(..., 60)` 无放回抽样，输出按 `idx` 升序落 `runs/index/probe60_v2.jsonl`（字段 `qid / idx / r0_f / n_gold` 与 probe60 同构，`r0_f` 取 06-R0 基线现算）。
- 校验：`n=60`、唯一 60、与 probe60 交集 **0**、剩余 **80** 题未动。首/末 qid：`0005` / `0199`。

## 阶段 1：离线上下文与硬关卡

| 臂 | 上下文 | 构建方式 |
|---|---|---|
| A | `data/cache/ctx_v4_4_p60v2.jsonl` | `src/build_v4_ctx.py --v44 --qids-file runs/index/probe60_v2.jsonl`，新写 rerank 缓存 `rerank_v4_4_p60v2.jsonl` / `rerank_v4_4_intra_p60v2.jsonl`，旧 rerank 缓存仅作只读 fallback |
| B | `data/cache/ctx_v4_7_compact_struct_p60v2.jsonl` | `src/build_ctx_v4_7_compact_struct_p60v2.py`（从既有 v4.7 脚本复制后仅改路径与 Top-3），在 A 的 Top-10 之上构建 |

B 冻结参数：无金标泄漏（`ew` 只在文末关卡统计区读）；Top-10 内 `overview` 软降权 `OVERVIEW_PENALTY=0.03`（同分保原序）；`marketing` 不放开；`overview` 软封顶 `3,800`、`SINGLE_CAP=8,000`；三轮配额（Pass 1 Top-1~3 均分增量 → Pass 2 排名 4..10 且全文 ≤2,500 短文补全 → Pass 3 Top-1~3 余量回补）；`BODY_BUDGET=20,000`，目录 `[Doc i]` 边界在预算外，硬校验 `effective_chars ≤ 22,000`。

**5 项硬关卡全 PASS**（`build_ctx_armB.log`）：n=60；双臂 all_hit **52/60 一致**；`max body_chars=19,998 ≤ 20,000`；`max effective_chars=21,473 ≤ 22,000`、触发 24,000 截断 **0 题**；同篇区间重叠 0。另复核两臂 qid 顺序与题集一致、40 位 article_id 泄漏 0。B 类（金标短文进 Top-10）20 题 / 21 篇，题级全文覆盖 13/20 → 19/20。平均纯正文 16,938.3、平均含目录总字符 18,160.3（A 11,237.2）。

## 阶段 2：端到端（冻结参数）

| 项 | 值 |
|---|---|
| 题集 | `runs/index/probe60_v2.jsonl`（60 题） |
| 作答 | `gpt-6.1-sol` @ WAN，`--max-tokens 1500 --escalation bypass` |
| 评委 | `gpt-6.1-sol` @ WAN，`--judge-samples 3 --g-samples 1`，**双臂均未加 `--skip-cr`（CR 实测）** |
| Arm A | `--ctx-file ctx_v4_4_p60v2.jsonl --prompt-mode deep_v2` → `armA_v4_4_deepv2.jsonl` |
| Arm B | `--ctx-file ctx_v4_7_compact_struct_p60v2.jsonl --prompt-mode deep_v2_struct` → `armB_v4_7_struct.jsonl` |

- 1 题连通性冒烟 `smoke1_armB.jsonl`（F/CR/G 全 1.0）通过后才开跑正式轮。
- Arm A 主 run：60/60、err=0、空答 0、缺评 0、trunc=0。
- Arm B 主 run：60/60，`0009` / `0014` 两题遇 `APIConnectionError` 空答；**原 jsonl 未覆盖**，用同参数只补跑这 2 题（`qids_retry_armB.txt` → `armB_v4_7_struct_retry.jsonl`，err/缺评 0），由 `src/r38_report.py` 合并成 `armB_v4_7_struct_final.jsonl`；合并后 60/60、err=0、空答 0、缺评 0、trunc=0。

## 阶段 3：结果（从最终 jsonl 现算，见 `paired_report.md` / `metrics.json`）

| 指标 | Arm A | Arm B（final） | ΔB−A | 90% CI | 判定 |
|---|---:|---:|---:|---|---|
| F | **0.8756** | **0.9058** | +0.0302 | [+0.0045, +0.0582] | **通过** |
| CR（实测） | 0.8657 | **0.9125** | +0.0468 | [+0.0098, +0.0853] | **通过** |
| G | 0.9880 | 0.9830 | −0.0050 | [−0.0137, +0.0032] | 无差异 |
| all_hit | 52/60 | 52/60 | 0 | — | 相同 |
| retrieval_recall | 0.8917 | 0.8917 | 0 | — | 相同 |
| 平均 prompt 字符 | 11,237.2 | 18,160.3 | +6,923.1 | +61.6% | 成本上升 |
| 平均 total token | 7,096.1 | 8,727.7 | **+1,631.6（+23.0%）** | [+1,521.7, +1,743.9] | 成本上升 |
| 平均延迟 ms | 29,769.5 | 40,721.9 | +10,952.4 | — | 成本上升 |

- 配对：逐题 F 涨 24 / 跌 10 / 平 26；两臂 all_hit 同为 52/60、独中均为 0。
- 判定规则：CI 跨 0 = 无差异，不跨 0 且 Δ>0 = 通过。**F 与 CR 均按规则通过**，但 ΔF 下界仅 +0.0045，小于 n=60 约 ±0.035 的分辨力，属**弱通过**，需要更大题集或异构评委复核；不据此替换胜出配置。
- ⚠️ **Arm B 相对 Arm A 同时换了 ctx 与 Prompt（2 变量），不可拆分归因**。
- ⚠️ **作答与评委同为 `gpt-6.1-sol`**，存在同族自评风险，F/CR/G 只作同尺子内部对照。

## 决定与停止点

- v4.7 紧凑结构化方案在**未见过的 60 题**上复现了方向一致的正向效果（F/CR 双通过、trunc=0、all_hit 不退化），成本为 token +23.0%；落在成本–精度前沿的「更高精度、更高成本」一侧，而不是免费午餐。
- 归档完毕即停止，**不得提前跑剩余 80 题**；是否开 holdout / 异构评委复核由用户决定。

## 产物

`runs/38_p60v2_ab/{NOTE.md,build_ctx_armA.log,build_ctx_armB.log,smoke1_armB.jsonl,smoke1_armB.log,qids_smoke1.txt,run_armA.log,run_armB.log,retry_armB.log,qids_retry_armB.txt,armA_v4_4_deepv2.jsonl,armB_v4_7_struct.jsonl,armB_v4_7_struct_retry.jsonl,armB_v4_7_struct_final.jsonl,paired_report.md,metrics.json,report.log,ablation.log}`；`runs/index/probe60_v2.jsonl`；缓存 `ctx_v4_4_p60v2.jsonl` / `ctx_v4_7_compact_struct_p60v2.jsonl` 及 p60v2 rerank 缓存；脚本 `src/build_ctx_v4_7_compact_struct_p60v2.py`、`src/r38_report.py`。
