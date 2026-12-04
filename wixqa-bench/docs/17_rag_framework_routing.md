# WixQA 终版 RAG 系统全链路框架与路由架构说明（R46 封板版）

> 本文档对应 **R38 Arm B / R46 Holdout80 封板架构**（`v4.7_compact_struct` 上下文 + `deep_v2_struct` Prompt + `gpt-6.1-sol` 作答）。
>
> **可视化架构大图**：
> - 详版全链路路由架构：[02_rag_framework_routing.png](assets/02_rag_framework_routing.png)
> - 极简骨架版框架图（汇报演示用）：[03_rag_skeleton_framework.png](assets/03_rag_skeleton_framework.png)

---

## 全链路 6 层操作路由总览表

| 层级 | 子模块 | 输入 | 核心逻辑与冻结参数 | 对应脚本 / 缓存产物 | 设计意图与实验依据 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Layer 1**<br>文档解析与多级结构化拆分 | **1A · L0 细粒度结构切分** | 6,221 篇 KB 原文 | • `H2/H4` 两级边界 + `300–400` 字语义累积，保单句原子性；<br>• `&lt;100` 字短块同 path 合并再平衡；<br>• 无标题文 `≤400 whole / &gt;400 nohead`；<br>• 表格三档切分（`≤600` 整表 / 按行 / 行内）+ 补齐完整 path。 | `src/chunk_struct_v3.py`<br>`data/cache/chunks_struct_v3_t300.jsonl`（**50,084 块**） | 绕过 R0 的前 3,000 字截断盲区（R06），同时消除 v2 切分的表格缺路径与超长块隐患（R21）。 |
| **Layer 1** | **1B · 规范父片合成** | 50,084 个 L0 块 | 按 `H2` 组执行三条件合成（同篇零重叠）：<br>• **条件 A（含 H4）**：独立问句/FAQ/地区/Template/`≥450` 字 H4 独立成片，其余合并至 `1,000–1,500` 字；<br>• **条件 B（长纯文本 H2）**：L0 边界切 `1,000–1,400`（硬上限 `1,500`），尾片 `&lt;350` 对半均分，第 `2..N` 片附加首块前 250 字入口句；<br>• **条件 C（表格隔离）**：前后落刀，同表头合并，`&gt;1,500` 按行切并复制表头。 | `src/build_v4_ctx.py`<br>`data/cache/v4_slices.jsonl`（**27,773 片**） | R12 证实「父节结构」与「Rerank」是两个独立 +10pp 开关；消除 R24-A 中 L1/BM25 同文重叠与 L2 截断盲区（R26）。 |
| **Layer 1** | **1C · 衍生结构与 0-Token 先验** | 6,221 篇 KB | • **骨架 Skeleton**：`[Title] + intro 前300字 + 全篇 H2/H4 目录树`（≤800 字）；<br>• **体裁 Doctype**：DeepSeek 标注 6 类（`howto/troubleshoot/overview/policy/reference/marketing`）；<br>• **术语表 Glossary**：清洗出 **69 产品线 + 160 核心词** + 第三方品牌。 | `build_v4_ctx.py`<br>`data/cache/doctype_deepseek.jsonl`<br>`data/glossary/typed.jsonl` | 骨架补回总览/排障题整篇信号（R18b）；术语表与体裁先验以 **0 Token** 成本接入防误判与差异化放开（R26）。 |
| **Layer 2**<br>双模态表示 | **2A · 稠密向量嵌入** | L0 块 / 规范父片 / 文章骨架 | 统一使用免费 **`BAAI/bge-m3`**（1024 维，L2 归一化，`.f32` 本地预计算）：<br>• `V0`：50,084 × 1024（L0 细块）；<br>• `Vs`：27,773 × 1024（规范父片主力）；<br>• `Vk`：6,192 × 1024（文章骨架）。 | `emb_v4_slice.{f32,meta.json}`<br>`emb_v4_skel.{f32,meta.json}` | R07 证伪付费换向量的必要性；用免费本地 `bge-m3` 配合多粒度与后续重排，性能不输付费 8B 嵌入（R21/R24-A）。 |
| **Layer 2** | **2B · 稀疏词法索引** | 6,221 篇原文 / 27,773 父片 | 使用 `tokenize_split` 标识符切分（保留驼峰/专名）：<br>• **整篇 BM25**：6,221 篇（44,024 词表）；<br>• **父片 BM25**：27,773 个父片倒排表。 | `src/bm25_index.py`<br>`data/cache/bm25_article_split.pkl` | R17 证实整篇标识符切分 BM25 配合补词是词法召回主力（+10pp 显著）；父片 BM25 用于细粒打分与篇内选片。 |
| **Layer 3**<br>非对称查询路由 | **3A · 向量路由（3 路）** | 用户原始提问 `Q` | **严禁补词**，原句 `Q` 经 `bge-m3` 编码 `qv` 后并行点积：<br>1. `dense_slice`（父片 Top-200，**w=1.00**）；<br>2. `dense_l0`（L0 Top-200 映射父片，**w=0.55**）；<br>3. `dense_skel`（骨架 Top-100 取篇内最高父片，**w=0.40**）。 | `build_v4_ctx.py::choose_candidates` | R15 证实弱模型补词喂向量掉 11pp，因此严格执行「向量吃原句、词法吃补词」的非对称路线。 |
| **Layer 3** | **3B · BM25 词法路由（2 路）** | `Q` + R16/R17 补词 + 术语表 | 1. **LLM 补词**：DeepSeek 回忆标题 + 10–14 条官方词；<br>2. **产品线护栏**：问句产品线 / `p16∩p17` 交集过滤 + 第三方支付竞品剔除；<br>3. **术语追加**：Glossary 0-Token 核心词（≤5 条）；<br>4. 并行打分：`bm25_article`（整篇 Top-100 映射父片，**w=1.00**）+ `bm25_slice`（父片 Top-150，**w=0.75**）。 | `build_v4_ctx.py::qexp_with_guard`<br>`runs/17_subagent_terms/terms.jsonl`<br>`data/cache/exp_terms_deepseek_v41.jsonl` | 解决 R17 暴露的“补词放大产品线误判（如把问题认错成 Wix Portfolio/Bookings）”风险（R26/R27）。 |
| **Layer 3** | **3C · 5 路非对称 RRF + Rank-Union** | 5 路排序列表 | `RRF(s) = Σ w_c / (60 + rank_c(s))`；<br>`Dense_RRF Top-15 ∪ BM25_RRF Top-15` 无条件保底直通 + 总 RRF 补齐至 **100 个唯一父片**。 | `build_v4_ctx.py::choose_candidates` | 解决 R17 多文档题“上游补词有效、下游合并吃不到”的瓶颈；`depth=100` 为 R12d 验证的最优池深。 |
| **Layer 4**<br>精排与先验 | **4A · Cross-Encoder 精排** | 原始提问 `Q` + 100 候选父片 | `Qwen/Qwen3-Reranker-8B`（Batch=25）重排，**篇内/头部排序 100% 与 RRF 解耦**；按篇取最高分代表文章竞争 Top-10。 | `rerank_v4_4_*.jsonl` | R14-3 证实 8B 重排贡献主力精排增益；R27 证实纯 Reranker 排序解耦优于混权。 |
| **Layer 4** | **4B · 篇级 0-Token 调控** | Rerank 分数 + 标题 + Doctype | • **规则 A**：未提 POS 词，POS 文章乘 `×0.78`；<br>• **规则 B**：未指明编辑器，`Studio/Editor X/ADI` 乘 `×0.85` + **同名克隆折叠**（只留最高 1 篇）；<br>• **规则 C**：未提白名单外部电商渠道，乘 `×0.78`；<br>• **第 10 槽保底收紧**：`rerank ≥ 0.95`、无冲突、非 `feature_request`，软上限 600 字。 | `build_v4_ctx.py`（`--v44`） | 零 Token 清理克隆冗余与子场景错配，将 `all_hit` 稳定推升至 **85.0%–86.7%（52/60, 68/80）**（R32/R46）。 |
| **Layer 5**<br>上下文装配 | **5A · 绕池文内补片与结构修补** | 冻结 Top-10 文章名单 | • 绕过 100 池拉取 Top-10 篇内**全量父片**，用 `Qwen3-Reranker-8B` 补分；<br>• **修补 ①**：&lt;400 字概念 H2 强绑紧邻行动 H2（防有帽无步）；<br>• **修补 ②**：长 H2 中间分片补齐首片并剥离重复 250 字导语（防断头）。 | `build_v4_ctx.py`（`--v44`）<br>`rerank_v4_4_intra_*.jsonl` | 解决 R26–28 遗留的“文章找对但答案段不在 100 池里”以及单节被截断的问题（R32）。 |
| **Layer 5** | **5B · v4.7 紧凑结构化装配** | Top-10 文章原文与切片 + Doctype | • **差异化放开**：`marketing` 不放开；`overview` 降权 `0.03` 且封顶 `3,800`；其余单篇上限 `8,000`；<br>• **三轮均衡配额**：Pass 1 Top-1~3 均分增量 → Pass 2 Rank 4..10 的 `≤2,500` 字短文补全 → Pass 3 余量回补 Top-1~3；<br>• **双预算封装**：纯正文 `20,000` 字 + 顶部 `=== Candidate Documents ===` 目录 + `[Doc i] ... [/Doc i]`，总有效字符 `≤22,000`。 | `src/build_ctx_v4_7_compact_struct_*.py`<br>`data/cache/ctx_v4_7_compact_struct_*.jsonl` | R36 将 CR 推过 90%，R38 瘦身到 20K/22K 兼顾精度与成本（p60v2 F=0.906/CR=0.913，holdout80 CR=0.949，0 截断）。 |
| **Layer 6**<br>生成与验收 | **6A · 运行时注入生成** | `deep_v2_struct` + 结构化上下文 | `agent.py` 原文零修改，运行时注入 `deep_v2_struct`（目录全览 → 全扫描软去噪 → 多场景全展开禁反问 → 完整清单）；`gpt-6.1-sol` 作答（`max_tokens=1500`、`escalation=bypass`）。 | `src/run_agent13.py` | R30（+5.6pp）与 R35（+8.4pp）证实 Prompt 软去噪与多场景指令是释放强模型与高 CR 的最大单变量杠杆。 |
| **Layer 6** | **6B · 异构评委闭环封板** | 生成答案 + 金标 | 异构评委 **`qwen3.8-flash`**（`F×3 / G×3 / CR×1` 实测）在完全未见过的 `holdout80` 上一次性盲测验收（R45 120 题消偏 + R46 80 题封板）。 | `runs/45_hetero_rejudge_qwen38_120/`<br>`runs/46_holdout80_final/` | R45 破除自评质疑（vs R0 +16.6pp）；R46 盲测锁定 **F=0.9242 (+9.5pp) / CR=0.9494 / G=0.9944 (+4.7pp)**，正式封板。 |
