# 21 · v3 结构切分与 A/B 离线检索对比（probe60，E2E 阻塞）

- **日期**：2026-11-26
- **等级**：L0（离线切分 + 检索 + 重排，probe60 `n=60`）；Phase 3 端到端因外部 API 故障阻塞，**未产生端到端 jsonl，无 F / CR / G**
- **脚本**：`src/chunk_struct_v3.py`（Phase 1）、`src/build_ab_v3_ctx.py`（Phase 2）
- **产物**：
  - `data/cache/chunks_struct_v3_t300.jsonl`（50,084 块）
  - `data/cache/ctx_ab_v3_A_p60.jsonl`（方案 A 上下文，60 题）
  - `data/cache/ctx_ab_v3_B_p60.jsonl`（方案 B 上下文，60 题）
  - `data/cache/ab_v3_metrics_p60.json`（probe60 离线汇总指标）
  - `data/cache/ab_v3_qexp_p60.jsonl`、`data/cache/v3_A_l1.jsonl`、`data/cache/v3_A_l2.jsonl`、`data/cache/v3_B_win.jsonl`、`data/cache/rerank_v3_{A,B}_p60.jsonl`

---

## Phase 1：v3 结构切分修复（`src/chunk_struct_v3.py`）

在 v2（`src/chunk_struct.py`）基础上修复四项问题并保留三档表格切分规则：
1. 段内短块（`<100` 字）合并与边界再平衡（同一 `(article_id, path)` 内，≤400 软上限，不跨 path、不混表格）。
2. 超长块（`>400` 字）治理：无标题文章阈值对齐 cap=400（≤400 为 `whole`，>400 走 `nohead` 单元切分）、修正 `accumulate` 空格计长漏算与无界尾部合并、修正 Tier C `cell_subunits` 漏切与同行前缀预算。
3. 表格块 `path` 补齐，消除位于导语或无标题文章的表格仅有篇名的问题。
4. 统一五类节点输出规范字段（`intro` 6,428、`section` 21,944、`h4` 17,145、`h3` 5、`whole` 1,713、`nohead` 1,703、`table_a` 200、`table_b` 648、`table_c` 298）。

### v3 vs v2 实测统计（`body` 长度口径，直接核实自 jsonl）

| 指标 | v3 (`chunks_struct_v3_t300.jsonl`) | v2 (`chunks_struct_v2_t300.jsonl`) |
|---|---:|---:|
| 总块数 | **50,084** | 48,002 |
| 覆盖文章数 | **6,192 / 6,221** | 6,192 / 6,221 |
| `ew200` 金标缺失文章 | **0 / 209** | 0 / 209 |
| `<100` 字块数 / 占比 | **1,846 / 3.69%** | 2,160 / 4.50% |
| 同 `(article_id, path)` 非表格非孤立 `<100`（`non_solo_lt100`） | **56** | 369 |
| `>400` 字块数 / 占比 | **301 / 0.60%** | 2,325 / 4.84% |
| 非表格 `>400` 字块数 | **5** | 2,018 |
| `whole >400` 块数 | **0** | 652 |
| 最大长度 / 非表格最大长度 | **695 / 568** | 1,457 / 1,457 |
| 表格缺 `>` 层级路径（`table_no_gt`） | **0 / 1,146** | 317 / 1,133 |
| 长度分位（p10 / p25 / p50 / p75 / p90 / p99 / mean） | 131 / 187 / 271 / 327 / 366 / 399 / 257.6 | 128 / 191 / 283 / 339 / 381 / 497 / 268.8 |

---

## Phase 2：方案 A vs 方案 B 离线检索与重排（`probe60`，n=60）

### 共享冻结条件

- 题集：`runs/index/probe60.jsonl`（60 题，60/60 qid 逐条对齐）
- 查询向量：复用 `data/cache/qvec_bge_m3.jsonl`（60/60，`BAAI/bge-m3`）
- BM25 补词：复用 `runs/17_subagent_terms/terms.jsonl`（60/60，缓存至 `data/cache/ab_v3_qexp_p60.jsonl`）
- 重排模型：统一 `Qwen/Qwen3-Reranker-8B`（分别缓存至 `rerank_v3_A_p60.jsonl` / `rerank_v3_B_p60.jsonl`）
- 后处理装配约束：单篇上限 `<= 2` 段、总段数 `k_max=10`（`min_keep=3`、`thresh=max(0.05, top1*0.25)`）、同篇段相邻且按原文 `seq` 升序排列（两份 ctx 均校验通过）。

### 两条候选链路

- **方案 A（结构父子流）**：L0=50,084、L1=31,454（同 path 连续拼接 ≤1,500 字，表格单块）、L2=22,108（前两级首片 ≤1,500 字）、BM25=15,096（1,200–1,500 字）；三层各取 top-200 RRF(k=60) + L0 top-40 保底映射 L1 top-150 ∪ BM25 top-150 → ≤300 候选送 rerank。
- **方案 B（优化滑窗流）**：Windows=32,412（H2 内非表格 step=2 滑窗 600–900 字、硬上限 1,200 字，表格独立成窗）、BM25=33,560（600–800 字）；滑窗 dense top-150 ∪ BM25 top-150 → ≤300 候选送 rerank → 同 H2 相邻或重叠非表格窗合并去重后按原文 `seq` 重拼。

### 结果（同一批 `probe60` 60 题，直接核实自 jsonl）

| 方案 / 历史对照 | 嵌入 / 重排 | `any_hit@10` | `all_hit@10`（硬） | `retrieval_recall` | 平均段数 | 平均字符 | 平均独立篇数 | 端到端 F / CR / G |
|---|---|---:|---:|---:|---:|---:|---:|---|
| **Plan A（结构父子流）** | bge-m3 / Qwen3-Reranker-8B | 0.8500 (51/60) | **0.7333** (44/60) | 0.7972 | 9.93 | 8,425.9 | 6.68 | *阻塞未跑* |
| **Plan B（优化滑窗流）** | bge-m3 / Qwen3-Reranker-8B | **0.8667** (52/60) | **0.7333** (44/60) | **0.8056** | 9.92 | **7,963.3** | **8.02** | *阻塞未跑* |
| **14-4**（历史最好探针） | Qwen3-8B / Qwen3-Reranker-8B | 0.8333 (50/60) | 0.7333 (44/60) | 0.7889 | — | 14,019.4 | — | 0.794 / 0.826 / 0.927 |
| **13-hybrid**（bge 对照） | bge-m3 / bge-reranker | 0.8000 (48/60) | 0.6667 (40/60) | 0.7389 | — | 13,823.3 | — | 0.740 / 0.843 / 0.885 |
| **R0**（整篇 4000，probe60 子集） | 阿里云 v3 / 无重排 | 0.7833 (47/60) | 0.6167 (37/60) | 0.7056 | 10.00 | 20,860.3 | 10.00 | 0.727 / 0.804 / 0.899 |

### 配对统计检验（McNemar exact test on `probe60`）

- **Plan A vs Plan B**：
  - `all_hit@10`：A 独赢 1 题 / B 独赢 1 题 / 同中 43 题 / 同失 15 题，`p=1.0000` → **无差异（完全打平）**。
  - `any_hit@10`：A 独赢 0 题 / B 独赢 1 题 / 同中 51 题 / 同失 8 题，`p=1.0000` → **无差异**。
  - 形态差异：Plan B 字符比 Plan A 少 **5.5%**（7,963.3 vs 8,425.9，−462.6 字），覆盖独立文章多 **+1.34 篇**（8.02 vs 6.68），`retrieval_recall` 略高 +0.0084。
- **vs 14-4**：Plan A（+5/−5，`p=1.0000`）与 Plan B（+4/−4，`p=1.0000`）在 `all_hit@10` 上均与 14-4 **持平（0.7333）**，但检索侧使用免费的 `bge-m3` 替代了 4096 维 `Qwen3-Embedding-8B`，且上下文字符减少 **~40–43%**（8.0–8.4K vs 14.0K）。
- **vs 13-hybrid**：Plan A & Plan B `all_hit@10` 均净胜 +4 题（+8/−4，`p=0.3877`，无差异），字符减少 **~39–42%**。
- **vs R0（probe60）**：Plan A & Plan B `all_hit@10` 均净胜 +7 题（+9/−2，`p=0.0654`，+11.67 pp），字符减少 **~60–62%**。

---

## Phase 3：端到端阻塞说明（未生成 jsonl）

原定使用 `--ctx-file` 运行 60 题端到端回答与评审，因两个后端均受阻而未执行，未创建任何端到端 jsonl：
1. **阿里云百炼（`https://dashscope.aliyuncs.com/compatible-mode/v1`，`qwen3.7-flash`）**：
   - `trust_env=True` 报 `ImportError`（`ALL_PROXY=socks5://127.0.0.1:7897` 缺少 `socksio`）；
   - `trust_env=False`（直连与 `proxy=http://127.0.0.1:7897` 均同）报 `APIConnectionError / ConnectError('[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1000)')`。
2. **WAN API（`https://api.dwai.cloud/v1`）**：
   - `GET /models` 返回 8 个模型：`['codex-auto-review', 'gpt-5.6-sol', 'gpt-5.6-terra', 'gpt-6-astra', 'gpt-6-sol', 'gpt-6.1-sol', 'gpt-6.2-astra', 'gpt-6.2-sol']`；
   - `gpt-6.1-sol` / `gpt-6-sol` / `gpt-6-astra` 冒烟正常，但 `R0-GPT` 使用的作答模型 `gpt-6-luna` 已不在 `/models` 中，请求返回 `404 NotFoundError`（`model_not_found`），直接换作答模型将与 `R0-GPT` 尺子不可比，故未强行运行。

---

## 关卡判定与决定

- **离线检索对比判定**：**无差异（Plan A vs Plan B `all_hit@10` 同为 0.7333，McNemar `p=1.0000`）**。两者均仅用 `bge-m3` 向量 + 17 轮补词 BM25 + `Qwen3-Reranker-8B` 在约 8.0–8.4K 字符下达到与 14-4（14.0K 字符）相同的 `all_hit@10`（0.7333）。
- **端到端判定**：**阻塞未判定**。由于上下文字符从 14K 压至 ~8K（−40~43%），参考 12b 教训（「可见率/检索命中不能替代 CR」），短窗口/父子流是否会以牺牲 CR 为代价换取字符压缩，必须等端到端跑通后方可定论。
- **下一步**：
  1. 修复百炼网络/SSL 连通性（或确定新 GPT 作答模型并重跑 R0 锚点建立可比尺子）后，直接用 `run_agent13.py --ctx-file` 对 `ctx_ab_v3_A_p60.jsonl` 与 `ctx_ab_v3_B_p60.jsonl` 补跑 60 题端到端对照；
  2. 在 `200 题` 上按 `120 开发 / 80 测试` 切分 held-out 后再做全量确认。

---

## Phase 3 补记（2026-11-26 下午）

百炼网络恢复后已用 `--ctx-file` 补跑 60 题端到端，结果**推翻本页"离线无差异"的读法**：

| | F | CR | G | 全命中 | 字符 |
|---|---:|---:|---:|---:|---:|
| 24 方案 A（父子流） | **0.779** | 0.808 | 0.906 | 0.733 | **8,426** |
| 25 方案 B（滑窗流） | 0.717 | 0.778 | 0.876 | 0.733 | 7,963 |
| 14-4（历史） | 0.794 | 0.826 | 0.927 | 0.733 | 14,019 |

- **A 打平 14-4**（ΔF −0.014，90% CI [−0.062, +0.037] 跨 0）且字符 −40%。
- **B 显著更差**（vs A：ΔF −0.063，CI [−0.123, −0.008] 不跨 0），只省 5.5% 字符。
- 检索侧 A/B 完全相同（`all_hit` 0.7333、`recall` 0.7972/0.8056 与本页逐位一致）→ 差别全在喂入形态，不在检索。

详见 `runs/24_ab_v3_A_p60/NOTE.md`、`runs/25_ab_v3_B_p60/NOTE.md`。
