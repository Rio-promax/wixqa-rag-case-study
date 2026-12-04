# v4.4 完整精确修改方案（规格书）

> 状态：规格定稿（2026-11-27）。所有参数、边界与防退步关卡经全量数据与源码核对后冻结。

以下是经全量数据与源码逐行校准后的 **`v4.4` 完整精确修改方案**——严格做到**不漏一项已确认改动、不添一项未验证逻辑、所有参数与边界全部定死**，可直接作为实现规格书。

---

## 零、严格冻结边界（严禁触碰）

1. **只读文件不改**：[agent.py](file:///d:/Codex/学习/wixqa-bench/agent/agent13/agent.py)（`sha256` 前缀保持 `7a850e16`）、`data/raw/*`、既有 `runs/**/*.jsonl`、既有缓存 `v4_slices.jsonl` / `emb_v4_slice.*` / `rerank_v4_p60.jsonl` / `ctx_v4_3_p60.jsonl`。
2. **上游检索池不动**：[build_v4_ctx.py](file:///d:/Codex/学习/wixqa-bench/src/build_v4_ctx.py) 中 `build_slices`、5 路非对称 RRF、`qexp_with_guard`（含 `p16 & p17` 与 `glossary_extra`）、`choose_candidates` 保持原样，**不重切全库、不重算向量、100% 复用既有 100 候选精排缓存**。
3. **Prompt 基线不覆写**：[run_agent13.py](file:///d:/Codex/学习/wixqa-bench/src/run_agent13.py#L330-L336) 的 `--prompt-mode deep` 原文保持冻结（执行版 `agent_src_sha` 仍为 `17ab4dfd0e1e`），**不在本轮原地篡改 `DEEP_PROMPT_REPLACE`**（避免破坏单变量归因及误伤 14/60 道否定类标准答案题）。
4. **评测尺子冻结**：作答 `qwen3.7-flash`（思考关闭，`--escalation bypass`）；评委 `<wanAPI gpt-6.1-sol>`（`F×3 / G×1 / CR×1`）。

---

## 一、`src/build_v4_ctx.py` 精确修改清单（新增 `--v44` 模式）

所有改动严格限定在**精排补分与装配层**，输出到独立新路径 `data/cache/ctx_v4_4_p60.jsonl`、`data/cache/v4_4_metrics_p60.json`、增量重排缓存 `data/cache/rerank_v4_4_intra_p60.jsonl`。

### 1. 开关清理与继承（去芜存菁）
- **保留开启**：`editor_ortho=True`、`step_a_trim=True`。
- **明确关闭**：`use_jev=False`、`tight_reserve=False`、`twin_split=False`、`rank45_expand=False`；移除恒不触发的 `intro_attach` 分支。

### 2. 篇级排序先验：3 条 0-Token 软降权 + 1 处冲突解耦（改 `_art_prior_mult` 与篇间去重）
1. **解耦 `ed_conflict` 与 `pl_conflict`**：
   - 将 [build_v4_ctx.py](file:///d:/Codex/学习/wixqa-bench/src/build_v4_ctx.py#L1097-L1101) 中的 `ed_conflict` 从 `pl_conflict` 布尔值中拆出单独返回：`pl_conflict` 仅代表产品线/竞品支付冲突（用于控制全文回扩门控）；`ed_conflict` 仅做排序乘子降权及阻断 `lexical_floor`，不再误封同文回扩。
2. **规则 A — `POS` 子场景软降权（治 `0040` Doc 1、`0035` Doc 6）**：
   - 当问题未出现 POS/硬件词（`pos / point of sale / retail / card reader / terminal / receipt printer / cash drawer / barcode / in-person`），且文章标题以 `Wix Retail POS:` 或 `Wix Mobile POS:` 开头时，乘 **`×0.78`**，并标记 `pos_conflict=True`。
3. **规则 B — 非默认编辑器全触发软降权 + 同名克隆折叠（零误杀腾槽位）**：
   - 放宽原 `editor_ortho` 仅在“问题显式提了单一编辑器”才触发的限制：**当问题未显式提及任何编辑器（`q_editors` 为空）时，默认期望为标准 `wix_editor`**——对标题前缀为 `Studio Editor: / Wix Studio: / Editor X: / Wix ADI: / ADI:` 的候选文章统一乘 **`×0.85`**（标 `ed_conflict=True`；问题显式指明某单一编辑器时，异端仍乘 `×0.80`）；
   - **精确同名克隆折叠**：当问题未提非默认编辑器时，对去掉编辑器前缀（`Wix Editor: / Studio Editor: / Wix Studio: / Editor X: / Wix ADI: / ADI:`）后 `lower().strip()` 完全相同的文章族，在选入 Top-10 时**只保留 `art_final` 最高的 1 篇**（若分差 `< 0.02` 优先保留 `Wix Editor:` 版）。
4. **规则 C — 垂直第三方渠道白名单软降权（治 `0035` Doc 3 `Wish Shop`，规避 Google/Instagram 误杀）**：
   - 仅针对明确白名单内的独立外部电商/履约渠道（`wish / etsy / amazon / ebay / printful / modalyst / shipstation / aliexpress / tiktok shop`）：若文章标题含上述渠道专名（单词边界匹配）而问题未提及该词，乘 **`×0.78`**（**严禁**对 `Google / Gmail / Instagram / Facebook / PayPal / Stripe / Square` 等高频泛指品牌套用此规则）。

### 3. 第 10 槽 `lexical_floor`：只收紧、不删除（保 `0113` 命中，砍干扰预算）
- 保留第 10 槽词法保底机制（确保 `0113` 不掉榜），将 [第 1310–1315 行](file:///d:/Codex/学习/wixqa-bench/src/build_v4_ctx.py#L1310-L1315) 准入条件从 `best_rerank >= 0.90` 收紧为：
  - `best_rerank >= 0.95`
  - `not rec["pl_conflict"]` 且 `not rec["ed_conflict"]` 且 `not rec["pos_conflict"]`
  - 若 `not q_feature`，排除 `article_type == "feature_request"`。
- **配额约束**：由 `lexical_floor` 补入的第 10 槽文档，除非其 `doctype == "overview"`（如 `0113`），否则单篇软上限锁定为 **`600` 字**，不参与下方的新增扩段。

### 4. 绕过 100 池的「Top-10 文内补片」与非对称配额装配（总预算硬封顶 `13,000` 字）
确定最终入选的 Top-10 文章列表 `picked_records` 后，执行文内全切片补分与结构化选段：
1. **池外切片补分（落独立缓存 `rerank_v4_4_intra_p60.jsonl`）**：
   - 对 `picked_records`（最多 10 篇）每篇文章从 `art_all_map`（源自 `v4_slices.jsonl`）取回该篇**全部切片**；
   - 凡不在原 100 候选精排缓存中的切片，调用 `Qwen3-Reranker-8B` 补算 `(question, slice["text"])` 分数并持久化缓存（每题平均仅 ~62 片增量）。
2. **非对称单篇配额与总预算**：
   - **总预算硬封顶**：`budget = 13,000` 字符（含 `[Doc i]` 标题、`\n---\n` 与 `run_agent13` 的 `n-1` 个连接换行符，仍低于 `14-4` 的 `14,019` 字）；
   - **Rank 1–5（前 5 篇）**：
     - **中短篇步骤/排障/总览全文回扩**：若 `rank in (0, 1, 2)`（前 3 篇）、原文总长 `<= 2,500` 字、`doctype in ("howto", "troubleshoot", "overview")`（或含步骤特征）、非纯 FAQ、`best_rerank >= 0.96` 且 `not pl_conflict`，直接整篇全文回扩；
     - **其余前 5 篇**：从该文**全量切片**按纯 Reranker 分数选最多 **2 片**非重叠片（第 2 片门槛 `rerank >= 0.90`），单篇上限 **`1,800` 字**（若总长不足 `1,300` 字且有余量，保留原相邻同质片顺延补足逻辑）。
   - **Rank 6–10（后 5 篇，治 `0035` Doc 8、`0102` Doc 6/10、`0113` Doc 10）**：
     - 取消原 `680` 字一刀切截断；除受限 `lexical_floor` 槽外，允许从该文**全量切片**中选 1–2 片非重叠高分片（第 2 片门槛 `rerank >= 0.92`），单篇上限 **`1,000` 字**。
3. **两条文内结构完整性修补（零重切解决“断头”与“有帽无步”）**：
   - **规则 ①（短概念 H2 → 紧邻行动 H2 强制绑定，治 `0110` / `0058`）**：在篇内选定切片集合后，检查**每一个已选入的切片 $s$（包括第 1 片或第 2 片，不限 Top-1）**——若 $s$ 长度 `< 400` 字且不含步骤（或为导语节），而 `art_all_map` 中紧邻下一片 $s_{\text{next}}$（`s_next.start_seq == s.end_seq + 1`）的 `h2_label` 以 `To / How to / How do I / Step / Tips`（不区分大小写）开头且尚未选入，则**强制将 $s_{\text{next}}$ 连带并入该篇**；触发该绑定且 `rank < 5` 时，该篇单篇上限临时放宽至 **`2,300` 字**（确保 `0110` 的 `713 + 219 + 1341 = 2,273` 字完整保留不被裁断）。
   - **规则 ②（长 H2 中间分片 → 同节首片按序补齐，治 `0098` 从 Step 3 起喂）**：若选入的某片满足 `part_index > 0`（属于超 1,500 字长 H2 的中间分片），且同 `h2_key` 的首片 `part_index == 0` 尚未选入，则在单篇配额允许范围内优先将该 H2 的 `part_index == 0` 补入，并**去除拼接时第 `2..N` 片头部的 `prefix_chars`（250 字 `...` 重复导语）**。

---

## 二、`src/run_agent13.py` 精确修改清单

1. **新增 `--max-tokens` 命令行参数**：
   - 在 `argparse` 中新增 `--max-tokens`（`type=int, default=None`，留空时沿用原有逻辑：`think_on` 取 `max(C.ANSWER_MAX_TOKENS, 4000)`，否则取 `C.ANSWER_MAX_TOKENS`，保证不传参时 100% 向后兼容）；
   - 显式传入 `--max-tokens 1500` 时，`ans_max_tokens = 1500`（第 764 行 `rec["config"]["max_tokens"]` 已自动记录该值）。
2. **核查并统一 `judge_usage` 记账口径**：
   - 确保 `metrics.score_item` 在 `--skip-cr` 与常规模式下只累加当次真实发起的评委 API token，不重复计入。

---

## 三、离线防退步双层关卡（端到端开跑前必验）

生成 `ctx_v4_4_p60.jsonl` 后、调用端到端 LLM 之前，用脚本执行以下质检：
1. **硬阻断关卡（任一不过禁止开跑 E2E）**：
   - 60/60 题同篇区间重叠 `overlap_pairs == 0`；
   - 60/60 题 `total_chars + n_docs - 1 <= 13,000`；
   - 文章级 `all_hit >= 51/60`（不低于 R29/R30）；
   - 41 道高分基线题（`r0_f >= 0.7`）相对 R29/R30 **新增文章掉榜数 == 0**；
   - 60 题平均金标文章喂入字符 `avg_gold_chars >= 1,349`（不低于 R29/R30，预期提升至 `~1,800–2,100` 字）。
2. **软复核关卡（触发则先人工核对文本再开跑）**：
   - 41 道高分题中，若出现单题 `gold_chars` 相对 R29/R30 缩减 **`> 30%`**，打印该题前后片段 diff 确认属于“去除重复前缀/冗余导语”而非误删核心段后，再放行 E2E。

---

## 四、标准实验执行序列（严格单变量可归因）

按顺序执行以下 3 步（每步独立落新目录，遵守 [AGENTS.md](file:///d:/Codex/学习/wixqa-bench/AGENTS.md#L164-L185) 归档规则）：
1. **基线补齐（可选但强烈建议）**：用 `14-4` 原上下文 + `--prompt-mode deep` + `--max-tokens 1500` 跑一次 60 题（`gpt-6.1-sol` F×3/G×1/`--skip-cr`），拿到公平同 Prompt 下的 `14-4` 真实水位；
2. **R32a（单变量验 `max_tokens`）或并入对比**：在 R30（`ctx_v4_3_p60` + `deep`）基础上放宽 `--max-tokens 1500`（或对比时同时输出未截断 57 题的配对 ΔF）；
3. **v4.4 主实验（`probe60`）**：`ctx_v4_4_p60.jsonl` + `--prompt-mode deep` + `--max-tokens 1500`（`F×3 / G×1 / CR×1`），与 R30 及 `14-4` 做 90% Bootstrap CI 配对检验；确认胜出后，再冻结最终胜出配置进入 **140 题留出集（`holdout140`）** 终审。
