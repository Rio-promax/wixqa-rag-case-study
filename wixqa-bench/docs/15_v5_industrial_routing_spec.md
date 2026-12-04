# v5 工业级三层处理架构与 JEV 证据充分性路由方案（归档规格书）

> 状态：方案归档（2026-11-27）。在完整保留 **L1 双级 `Qwen3-Reranker-8B` 精排底座** 的基础上，以 **强模型直出为主路线**（同步记录小模型高性价比并行路线为备选），并将 L2 证据充分性判别改为 **直接由 JEV（`POST /api/v1/decide`）输出校准概率 `noul`** 统一路由至直答或人工复核入口；第二步**不再生成文本内容**，直接把 JEV 判别分数/路由决策与阶段 1 的逐题得分按 `qid` 匹配核验。

---

## 一、工业级三层处理架构（保留 Rerank 核心，L2 改用 JEV 判别）

既然 R32 实测已确认严重幻觉极低（`G < 0.5` 为 `0/60`），整体设计不再过度投入防编造，而是以 **「高精度 Rerank 找齐材料 + 强模型直答提效 + JEV 题级证据充分性分流」** 为核心：

```text
用户问题
  │
  ▼
[L0 备用层 · 高频且难答] ──► 专家问答向量库（Golden QA Cache）
  │   高相似度命中（专治词面脱节顽疾 0126/0182/0149）──► 直接返回标准答案
  │   未命中
  ▼
[L1 检索与精排底座（核心保留，不可替换）]
  ├─ 多路粗召：5 路非对称 RRF（L0/父片/骨架向量 + 整篇/父片 BM25 + 补词防误判）→ Top-100 候选
  ├─ 一级精排：Qwen3-Reranker-8B 精排 + 0-Token 软降权（POS / 非默认编辑器 / 垂直渠道白名单）+ 克隆折叠 → Top-10 文章
  └─ 二级精排：Top-10 池外全切片 Qwen3-Reranker-8B 文内补分 + 同节首片补齐 → 高覆盖候选集（all_hit 86.7%, CR 83.3%）
  │
  ▼
[L2 强模型直答与 JEV 证据充分性路由层]（并列记录小模型高性价比备选路线，详见第二节）
  ├─ 主路线（路线 A · 强模型直出）：将 L1 产出的 Top-10（ctx_v4_4）送强模型（如 gpt-6.1-sol）直接作答
  ├─ 备选记录（路线 B · 小模型并行）：见第二节 B1/B2/B3
  │
  └─ JEV 题级证据充分性判别（POST /api/v1/decide，不删减上下文、不靠 Rerank 饱和分硬卡阈值）：
       ├─ is_sufficient >= τ（材料完整覆盖）
       │    ──► route = "AUTO_ANSWER"（AI 自动直答，escalation_reason = "NONE"）
       ├─ is_sufficient < τ 且 is_partial_missing_branch >= is_insufficient_hard_case（部分缺失）
       │    ──► 直接转 route = "ESCALATE_TO_HUMAN"（人工复核入口）
       │        escalation_reason = "PARTIAL_MISSING_BRANCH"（缺失分支）
       └─ is_sufficient < τ 且 is_insufficient_hard_case > is_partial_missing_branch（低频难题）
            ──► 直接转 route = "ESCALATE_TO_HUMAN"（人工复核入口）
                escalation_reason = "INSUFFICIENT_HARD_CASE"（难题无法答对）
                │
                └──► 两类转人工均附带 JEV 概率 + L1 Top-3 精排文档给坐席；
                     高频工单定期复盘沉淀回 L0 专家问答库
```

### 各层分工与红线
1. **L0 专家问答库（预留备用层）**：稍后落地，专门收口**高频 + 通用检索/精排也难覆盖的词面错配题**。**合规红线**：仅用于线上生产沉淀，严禁在 WixQA 离线评测中注入测试集金标答案。
2. **L1 双级 Rerank 检索底座（不可替换的核心）**：
   - 一级精排（100 候选 `Qwen3-Reranker-8B`）负责把真正相关的文章顶进 Top-10（`all_hit 86.7%`）；
   - 二级精排（Top-10 池外切片 `Qwen3-Reranker-8B`）负责把掉出 100 池的关键实操节捞回（`CR 83.3%`）。
3. **L2 JEV 题级判别与人工复核入口（区别于 R31 的失败用法）**：
   - **与 R31 的本质区别**：R31 是拿 JEV 做**段级硬删除**，误杀了 `0080` 核心段导致 −0.750；本方案**绝对不让 JEV 删改任何上下文**，只拿 JEV 对整题 `(question, context)` 做**纯题级证据充分性判别（输出校准 `noul` 概率）**。
   - **两出口统一转人工并区分原因**：无论属于 `PARTIAL`（缺次要分支/条件）还是 `INSUFFICIENT`（核心文档缺失/低频难题），在路由出口上**均直接转入人工复核入口（`ESCALATE_TO_HUMAN`）**，并通过 `escalation_reason` 明确区分 **`PARTIAL_MISSING_BRANCH`（缺失分支）** 与 **`INSUFFICIENT_HARD_CASE`（难题无法答对）**。

---

## 二、L1 精排之后：强模型主路线与小模型并行备选记录

在 **同一套 L1（多路召回 + `Qwen3-Reranker-8B` 双级精排）底座** 之上，明确以**路线 A（强模型直出）**作为本期主执行路线，**路线 B（小模型高性价比并行路线）**作为归档备选记录：

### 主执行路线 · 路线 A：强模型直出路线（本期执行）
- **做法**：直接复用 L1 精排产出的 `ctx_v4_4_p60.jsonl`（11.3K / `CR = 83.3%`），用强模型（如 `gpt-6.1-sol`）+ `--prompt-mode deep --max-tokens 1500` + `--skip-cr`（复用 R32 的 CR）直出作答，验证强模型对 10 篇精排文档的综合阅读与抗干扰上限（检验 `F/CR` 能否从 88.6% 拉回 `95%+`）。
- **⚠️ 评测纪律提醒**：若当前评委也是 `gpt-6.1-sol`，拿它作答并用同一模型打分存在 **self-preference（自评偏差）**（见 [config.py](file:///d:/Codex/学习/wixqa-bench/src/config.py#L64)）。做内部上限摸底有效，正式对外汇报时应加注同族自评说明或用异构模型交叉复核。

### 备选记录 · 路线 B：小模型高性价比并行路线（面向低成本高并发记录）
当生产环境需要控制成本或保留 `qwen3.7-flash` 等小模型时，在 **L1 双级 Rerank 之后** 并行记录以下三种高性价比方案（本期暂不为主跑，留档备查）：

| 方案 | 在 L1 Rerank 之后的做法 | 核心收益 | 成本特征 |
|---|---|---|---|
| **B1. 精排后再做一轮「不相关剔除 + 全文精读」** | L1 Rerank 先把 6,221 篇压到 Top-10（保住 86.7% 高召回）；再由轻量/更强筛选模型看 Top-10 的 `[Doc i] 标题 + 精排首段`（~1.5K 字），**剔除不相关干扰文、只留 1–3 篇**；最后把这 1–3 篇的**完整正文 / 全量核心节**（4K–6K 字）喂给小模型作答 | 保住 Rerank Top-10 的高召回，同时把金标密度从 15.6% 拉升到 **60–80%**，根治小模型在 11K 混合文档里的注意力稀释 | 总输入 token 比 R32 降 ~40%，仅多 1 次短输出（<60 tok） |
| **B2. L1 精排输出 + 小模型开启 `--thinking on`** | 零改检索与精排，直接对 `ctx_v4_4_p60.jsonl` 开启作答思考模式（[run_agent13.py](file:///d:/Codex/学习/wixqa-bench/src/run_agent13.py#L408) 已有现成参数） | 不加新节点，靠模型内部多步推理排雷对抗 11K 噪声 | 输出 token 与延迟增加 2–3× |
| **B3. L1 精排 8K 高密度基线（最低成本兜底）** | 保留 Rerank 排序与 POS/编辑器软降权，上下文预算锁在 R30 的 **8K 高密度档**（`F/CR = 95.2%`），仅叠加 `--max-tokens 1500` | 单次调用、最低延迟与成本，避免给尾部非金标扩胖 | 最低（8K 输入 + 单次生成） |

---

## 三、L2 JEV 证据充分性判别接口规格（不生成文本内容）

复用既有 [jev_client.py](file:///d:/Codex/学习/wixqa-bench/src/jev_client.py) 的 `jev_decide(state, questions, model="jev-latest")` 接口，每题仅发起 **1 次**题级 `POST /api/v1/decide` 请求，围绕 **4 条硬检查项**（产品/编辑器精确匹配、步骤可执行性、子问全覆盖、过程完整无断层）直接输出校准概率 `noul`：

### 1. 请求 `state` 与 `questions` 定义
- **`state`**：
  ```json
  {
    "question": "<customer question>",
    "context": "<concatenated [Doc 1]..[Doc N] text from ctx_v4_4_p60.jsonl>"
  }
  ```
- **`questions`（3 个 `type: "noul"` 布尔概率问项）**：
  ```json
  {
    "is_sufficient": {
      "type": "noul",
      "instructions": "Does the retrieved context match the exact Wix product or editor asked in the question and provide complete, actionable UI paths, steps, and conditions covering ALL parts of the customer's question?"
    },
    "is_partial_missing_branch": {
      "type": "noul",
      "instructions": "Does the retrieved context cover the main workflow or primary answer, while missing a secondary sub-question, branch, product variant, or edge condition?"
    },
    "is_insufficient_hard_case": {
      "type": "noul",
      "instructions": "Is the retrieved context missing the matching product/editor document or missing core actionable steps, making it impossible to answer the question reliably without guessing?"
    }
  }
  ```

### 2. 纯数值路由判定规则（Stage 2 不输出任何文本内容）
设阈值 $\tau$（默认取 `0.50` 起步，并在 Stage 2 做全区间阈值扫描）：
- 若 `p_sufficient >= τ`：
  - `route = "AUTO_ANSWER"`
  - `escalation_reason = "NONE"`
- 若 `p_sufficient < τ`：
  - `route = "ESCALATE_TO_HUMAN"`
  - 若 `p_partial_missing_branch >= p_insufficient_hard_case` → `escalation_reason = "PARTIAL_MISSING_BRANCH"`（缺失分支）
  - 否则 → `escalation_reason = "INSUFFICIENT_HARD_CASE"`（难题无法答对）

---

## 四、两阶段评测与逐题匹配核验流程

离线评测严格分两步，**第二步不生成答复文本、只跑 JEV 判别并按 `qid` 与阶段 1 得分做逐题匹配**：

1. **阶段 1：强模型直出作答与传统指标打分（测生成上限）**
   - 直接复用 L1 产出的 `data/cache/ctx_v4_4_p60.jsonl`，用强模型（如 `gpt-6.1-sol`）以冻结的 `--prompt-mode deep --max-tokens 1500`（加 `--skip-cr` 复用 R32 的 `CR=0.8327`）跑完 `probe60`；
   - 按现有口径评出逐题 `Factuality (F)` 与 `Groundedness (G)`，拿到强模型在当前上下文下的**纯作答真实分数**。
2. **阶段 2：JEV 证据充分性后置判别与 `qid` 逐题对齐核验（无文本输出）**
   - 对同一批 60 题（`probe60`）调用 `jev_decide`，不调用作答 LLM、不生成任何回复文本，仅落盘每题的 JEV 三项 `noul` 概率及 `route` / `escalation_reason`；
   - 按 `qid` 与阶段 1 的 `F`、`G` 以及 R32 的 `CR` 逐题合并成一张对齐表，核验以下三项指标：
     1. **逐题分数匹配表**：输出每题 `(qid, F_stage1, CR_R32, p_sufficient, p_partial, p_insufficient, route, escalation_reason)`，检查低 `F` / 低 `CR` 题是否被 JEV 给低分并拦截；
     2. **判别区分度**：计算 `p_sufficient` 与阶段 1 `F`、`CR` 的相关性（Spearman / Pearson）及对低分题（如 `F < 0.7` 或 `CR < 0.6`）的 **AUROC / 拦截召回率**；
     3. **阈值扫描与原因核准**：扫描阈值 $\tau \in [0.3, 0.8]$ 下的 **`Coverage × F@Auto` 曲线**，并抽检 `PARTIAL_MISSING_BRANCH` 与 `INSUFFICIENT_HARD_CASE` 两类标签是否与阶段 1 `CR` 及评委 `factuality_reason` 一致。
3. **最终收口指标**：以 **「强模型全集 F 上限」**、**「JEV 放行区 Coverage × F@Auto」** 与 **「JEV 转人工拦截准度」** 共同决定是否定稿推进 `holdout140` 与产品化交付。

---

## 五、可直接交给其他 AI 执行的完整指令（Runbook Prompt）

```markdown
# 任务：执行 WixQA-Bench v5（强模型直出 + JEV 证据充分性后置路由）probe60 两阶段评测

## 0. 开始前必读与硬约束（违反即中止）
1. 先完整阅读 `wixqa-bench/AGENTS.md` 与 `wixqa-bench/docs/15_v5_industrial_routing_spec.md`。
2. **严禁修改**：`wixqa-bench/agent/agent13/agent.py`（sha256 前缀须保持 `7a850e16`）、`wixqa-bench/data/raw/*`、既有 `wixqa-bench/runs/**/*.jsonl`、既有缓存（`ctx_v4_4_p60.jsonl` 等）、`src/build_v4_ctx.py`、`src/jev_client.py`、`src/run_agent13.py` 中的 `DEEP_PROMPT_REPLACE`（`deep_sha=17ab4dfd0e1e`）以及 `src/metrics.py` 的 judge prompt。
3. 本机 Python 环境统一使用 `wixqa-bench/.venv312/Scripts/python.exe`。所有路径相对 `wixqa-bench/` 执行。
4. **严禁提前跑 `holdout140`**：本任务只跑到 `probe60` 两阶段评测与归档完毕后**立即停止**，等待用户确认后再决定是否进入 140 题留出集。

## 1. 阶段 1：强模型直出作答与打分（`gpt-6.1-sol`）
在复用 L1 产出的 `data/cache/ctx_v4_4_p60.jsonl` 上，用强模型直接作答并评分：
- 题集：`runs/index/probe60.jsonl`（60 题）
- 上下文：`--ctx-file data/cache/ctx_v4_4_p60.jsonl`（跳过检索）
- 作答：`--answer-model gpt-6.1-sol`，显式传入 `--answer-base` 与 `--answer-key`（与 WAN 评委端点/密钥一致），`--prompt-mode deep --max-tokens 1500 --escalation bypass`
- 评委：`--judge-model gpt-6.1-sol --judge-samples 3 --g-samples 1 --skip-cr`（CR 直接复用 R32 的 `0.8327`）
- 输出：`runs/33_v5_sol_direct_p60/v5_sol_deep_mt1500.jsonl`（留存日志 `runs/33_v5_sol_direct_p60/run.log`）

**跑前先做 1 次 WAN `gpt-6.1-sol` 连通性探测**，确认正常后再跑全量 60 题；跑完用 `src/paired_report.py`（90% bootstrap CI，5000 次）对比 `32-v4.4`、`30-deep`、`14-4`、`06-R0`，并在报告中**显式标注同族自评（self-preference）风险**。

## 2. 阶段 2：JEV 证据充分性判别与逐题对齐（不生成回复文本）
1. **新建独立脚本 `src/eval_jev_routing.py`**（不改既有 `jev_client.py` / `build_v4_ctx.py`）：
   - 复用 `jev_client.jev_decide`；若运行环境 `jevtypesafeai.com` 遇到 DNS `getaddrinfo failed`，在 `eval_jev_routing.py` 进程内做 `socket.getaddrinfo` 映射到 `104.21.9.222`（保持原域名 Host/SNI 与 TLS 证书校验不变，参考 `runs/31_v4_3_jev_p60/NOTE.md`）。
   - **先做 1 题长度冒烟**：取 `ctx_v4_4_p60.jsonl` 中较长的一题（~12K 字符）调 `jev_decide`，确认不报长度超限且能稳定返回 `is_sufficient`、`is_partial_missing_branch`、`is_insufficient_hard_case` 三个 `noul` 概率，再跑全量 60 题。
   - **不调用任何作答 LLM，不输出客服回复文本**；每题仅调 1 次 `jev_decide`，`state={"question": q, "context": "\n".join(contexts)}`、`questions` 严格按 `docs/15_v5_industrial_routing_spec.md` 第三节定义，将原始 JEV 结果与路由字段落盘到 `runs/33_v5_sol_direct_p60/jev_routing_p60.jsonl`。
2. **按 `qid` 匹配核对，输出 `runs/33_v5_sol_direct_p60/jev_alignment_report.md`**：
   - 将每题 JEV 三个 `noul` 概率、路由（`AUTO_ANSWER` / `ESCALATE_TO_HUMAN`）及 `escalation_reason`（`NONE` / `PARTIAL_MISSING_BRANCH` / `INSUFFICIENT_HARD_CASE`）与 **阶段 1 的 `F`/`G`** 及 **R32 (`runs/32_v4_4_p60/v4_4_deep_mt1500_sol.jsonl`) 的 `CR`** 按 `qid` 对齐；
   - 现算并输出：① 逐题对齐总表；② `p_sufficient` 与阶段 1 `F`、R32 `CR` 的 Spearman/Pearson 相关性，以及对低分题（`F < 0.7`、`CR < 0.6`）的 AUROC 与拦截召回率；③ 阈值 $\tau \in [0.3, 0.4, 0.5, 0.6, 0.7, 0.8]$ 扫描的 `Coverage × F@Auto` 曲线；④ `PARTIAL_MISSING_BRANCH` 与 `INSUFFICIENT_HARD_CASE` 两类标签的逐题核验抽样。

## 3. 自动归档与汇报（完成后停止）
按 `AGENTS.md` §5.2 硬规则完成归档：
1. 写 `runs/33_v5_sol_direct_p60/NOTE.md`（记录两阶段结果、自评风险、JEV 连通与核验结论）；
2. 更新 `docs/10_experiment_inventory.md`、`docs/08_round_log.md`、`docs/09_handover.md`；
3. 重跑 `.\.venv312\Scripts\python.exe src\ablation.py --out runs/index/ablation_matrix.md`。

最终汇报给用户：① 阶段 1 强模型 `F / G` 与对比 CI；② 阶段 2 JEV 阈值扫描表（Coverage、F@Auto、低分拦截率与 AUROC）；③ 两种转人工原因标签的准确度抽检结论；④ 停止等待确认是否进 `holdout140`。
```
