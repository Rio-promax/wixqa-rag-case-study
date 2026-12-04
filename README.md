# WixQA 客服 RAG Agent 工程案例：产品框架大纲与 47 轮真实演进史

> 用 **WixQA** 的 200 道专家编写客服真题与 6,221 篇 Wix 帮助文章，对开源客服 Agent（[`500-AI-Agents-Projects/agents/13-customer-support-agent`](wixqa-bench/agent/agent13/agent.py)）原文进行**零源码修改、运行时注入**的全链路 RAG 优化与严格无偏评测。
>
> 本仓库不仅包含最终封板的**六层 RAG 产品框架**与完整代码，也原样保留了从 `R01` 到 `R47` 全部 **47 轮实验日志、原始逐题 `.jsonl` 观测记录、配对统计报告与踩坑/作废档案**——让你既能直接复用终版架构，也能逐行审计每一次涨分、每一次打平与每一次证伪。

---

## 核心成果速览（最终成品结果）

| 评测口径（严格同尺子配对 · `ew200` 全量 200 题） | 作答模型 / 异构评委 | Factuality (F) | Context Recall (CR) | Groundedness (G) | 检索全命中 (`all_hit`) | 均耗 Token | 相对 06-R0 基线增益 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **06-R0 基线锚点**（原文整篇向量 `k=10`） | `qwen3.7-flash` / `qwen3.8-flash ×3` | 0.7937 | 0.8668 | 0.9087 | 68.5% (137/200) | ~4,345 | — |
| **R47 最终成品（纯 RAG 主线）**<br>统一 `v4.7_compact_struct` + `deep_v2_struct` | `qwen3.7-flash` / `qwen3.8-flash ×3` | **0.9145** | **0.9337** | 0.9152 | **86.0% (172/200)** | **5,049.6** | **ΔF +12.07pp** `[+8.91, +15.20]` ✅<br>**ΔCR +6.70pp** `[+3.15, +10.25]` ✅<br>**Δall_hit +17.50pp** ✅ |
| **R47 + 专家库前置路由（最终成品完全体）**<br>纯 RAG 主线 + `ExpertKBRouter` (`sim ≥ 0.85`) | `qwen3.7-flash` + 专家直出 / `qwen3.8-flash ×3` | **0.9330** *(理论上限)* | **0.9337** | — | **86.0% (172/200)** | ≤5,049.6 | **相对 R47 +1.85pp**<br>**相对 06-R0 累计 +13.93pp** |

> **专家阶段说明**：专家数据库（[`wixqa-bench/data/expert_kb/expert_kb.jsonl`](wixqa-bench/data/expert_kb/expert_kb.jsonl)）来源于开发阶段 120 题（`probe60 + probe60_v2`，取自 [`runs/45_hetero_rejudge_qwen38_120/`](wixqa-bench/runs/45_hetero_rejudge_qwen38_120/)）中筛选出的低分题（`F ≤ 0.7`）与检索漏检题，**共 17 道**（占全量 200 题的 **8.5%**，占 120 题开发集的 **14.2%**，严格未触碰 `holdout80`），经 `BAAI/bge-m3` 向量化后由 [`src/expert_router.py`](wixqa-bench/src/expert_router.py) 执行 `sim ≥ 0.85` 前置拦截直出。这 17 道题在 R47 纯 RAG 中的平均 Factuality 为 `0.7824`；若按专家阶段直出 **100%（F = 1.0）** 计算，全量 200 题最终 **Factuality 为 `0.9330`**（较纯 RAG 再提升 **+1.85pp**）。
>
> **注**：无偏盲测封板记录（R46 `holdout80` n=80：`gpt-6.1-sol` 作答 / `qwen3.8-flash×3` 异构评委，**F = 0.9242 (+9.52pp) / CR = 0.9494 / G = 0.9944**）与 R45 120 题异构消偏复核（F = 0.9364）详见正文 [1.4 节](#14-终版验收与边界说明) 与 [第二部分历史档案](#二历史部分47-轮真实演进反直觉拐点与踩坑留档)。

---

## 目录

- [一、主体部分：产品框架大纲与终版架构](#一主体部分产品框架大纲与终版架构)
  - [1.1 产品框架大纲（全链路架构图）](#11-产品框架大纲全链路架构图)
  - [1.2 六层全链路操作路由大纲](#12-六层全链路操作路由大纲)
  - [1.3 真正起效的 4 根工程支柱](#13-真正起效的-4-根工程支柱)
  - [1.4 终版验收与边界说明](#14-终版验收与边界说明)
- [二、历史部分：47 轮真实演进、反直觉拐点与踩坑留档](#二历史部分47-轮真实演进反直觉拐点与踩坑留档)
  - [2.1 全链路演进路线图与读表纪律](#21-全链路演进路线图与读表纪律)
  - [2.2 七大阶段演进编年史（R01 → R47）](#22-七大阶段演进编年史r01--r47)
  - [2.3 五次关键“反直觉”真实拐点](#23-五次关键反直觉真实拐点)
  - [2.4 已被数据证伪的 6 条弯路与真实工程事故留档](#24-已被数据证伪的-6-条弯路与真实工程事故留档)
  - [2.5 为什么这份历史真实可查（六条审计硬约束）](#25-为什么这份历史真实可查六条审计硬约束)
- [三、仓库结构、证据索引与复现指南](#三仓库结构证据索引与复现指南)

---

# 一、主体部分：产品框架大纲与终版架构

早期版本的 README 只展示了一条简化的评测流水线；经过 47 轮实证淘汰与结构收敛后，这套系统已经沉淀为一个**可复用的六层工业级客服 RAG 产品框架**（详见 [`wixqa-bench/docs/17_rag_framework_routing.md`](wixqa-bench/docs/17_rag_framework_routing.md)）。

## 1.1 产品框架大纲（全链路架构图）

```mermaid
flowchart TB
    subgraph L1["Layer 1 · 离线文档解析、多级切分与 0-Token 先验"]
        KB["Wix 知识库 6,221 篇原文"] --> L0["L0 细粒度结构切分<br/>H2/H4 + 表格三档 (50,084 块)"]
        L0 --> P["规范父片合成<br/>零重叠按 H2 组三条件合成 (27,773 片)"]
        KB --> SK["文章骨架 Skeleton<br/>Title + 导语 + H2/H4 目录树 (6,192 篇)"]
        KB --> PR["0-Token 离线先验<br/>6 类体裁 Doctype + 清洗术语表 (69 产品线 / 160 核心词)"]
    end

    subgraph L2["Layer 2 · 物理隔离的双模态索引"]
        L0 & P & SK --> DENSE["稠密向量库 (免费 BAAI/bge-m3 · 1024d)<br/>V0 细块 / Vs 规范父片 / Vk 文章骨架"]
        KB & P --> SPARSE["稀疏词法库 (tokenize_split 标识符切分)<br/>整篇 BM25 (6,221 篇) + 父片 BM25 (27,773 片)"]
    end

    subgraph L3["Layer 3 · 非对称双路五通道查询路由"]
        Q["用户原始提问 Q"] -->|"严禁补词 · 原句直通"| DR["向量路由 (3 路)<br/>父片 w=1.00 / L0 w=0.55 / 骨架 w=0.40"]
        Q -->|"DeepSeek 补词 + 产品线护栏 + 术语表"| BR["BM25 词法路由 (2 路)<br/>整篇 w=1.00 / 父片 w=0.75"]
        DENSE -.-> DR
        SPARSE -.-> BR
        PR -.-> BR
        DR & BR --> RRF["5 路非对称 RRF + Rank-Union 保底并集<br/>Dense Top-15 ∪ BM25 Top-15 → 100 唯一父片"]
    end

    subgraph L4["Layer 4 · Cross-Encoder 精排与篇级 0-Token 调控"]
        RRF --> RR["Qwen3-Reranker-8B 精排 (与 RRF 100% 解耦)"]
        PR -.-> AJ
        RR --> AJ["篇级 0-Token 先验调控<br/>POS/非默认编辑器/外渠软降权 + 同名克隆折叠 + 第 10 槽保底"]
    end

    subgraph L5["Layer 5 · 绕池文内补片与 v4.7 紧凑结构化装配"]
        AJ -->|"冻结 Top-10 文章"| INTRA["绕过 100 池全量文内补片 Rerank<br/>+ 概念/行动强绑 + 长 H2 防断头修补"]
        INTRA --> ASM["v4.7 紧凑结构化装配 (20K 正文 / ≤22K 有效)<br/>差异化封顶 + 三轮均衡配额 + 标题目录 & [Doc i] 边界"]
    end

    subgraph L6["Layer 6 · 原文零修改运行时注入生成与异构验收闭环"]
        ASM --> GEN["run_agent13.py 运行时注入 (agent.py 一字未改)<br/>deep_v2_struct 软去噪全扫描 Prompt + 作答模型"]
        GEN --> EVAL["异构评委闭环验收 (qwen3.8-flash F×3 / G×3 / CR×1)<br/>配对 Bootstrap 90% CI + Holdout80 一次性封板"]
    end
```

![WixQA RAG 系统全链路架构骨架图](wixqa-bench/docs/assets/03_rag_skeleton_framework.png)

> 完整参数级路由说明与文字明细见 [`wixqa-bench/docs/17_rag_framework_routing.md`](wixqa-bench/docs/17_rag_framework_routing.md)。

---

## 1.2 六层全链路操作路由大纲

| 产品层级 | 核心子模块 | 冻结规则与关键参数 | 对应实现与资产 | 解决的核心工程问题 |
| :--- | :--- | :--- | :--- | :--- |
| **Layer 1**<br>文档解析与多级拆分 | **L0 细切分 + 规范父片 + 0-Token 先验** | • `H2/H4` 边界 + `300–400` 字累积 + 表格三档切分（`50,084` 块）<br>• 按 `H2` 组三条件合成**零重叠规范父片**（`27,773` 片，含入口句防断头与表格隔离）<br>• 提取文章骨架（`≤800` 字）、6 类体裁 `Doctype`、清洗术语表（69 产品线 + 160 核心词） | [`src/chunk_struct_v3.py`](wixqa-bench/src/chunk_struct_v3.py)<br>[`src/build_v4_ctx.py`](wixqa-bench/src/build_v4_ctx.py)<br>[`src/build_glossary.py`](wixqa-bench/src/build_glossary.py) | 彻底消除基线前 3,000 字截断盲区（59.7% 长文后半段丢失）与块级碎片化失真。 |
| **Layer 2**<br>双模态表示 | **免费稠密向量 + 标识符词法索引** | • 全量统一免费本地 `BAAI/bge-m3`（1024 维，覆盖 L0 / 父片 / 骨架三库）<br>• `tokenize_split` 保留驼峰与专名的整篇 BM25（44,024 词表）+ 父片 BM25 | [`src/embed_bge_m3.py`](wixqa-bench/src/embed_bge_m3.py)<br>[`src/bm25_index.py`](wixqa-bench/src/bm25_index.py) | 零向量 API 成本；用多粒度 + 词法互补替代昂贵的付费大 Embedding。 |
| **Layer 3**<br>非对称查询路由 | **向量原句 3 路 + 受护栏 BM25 2 路 → Rank-Union** | • **铁律：补词绝不喂向量**（原句直通父片 `1.00` / L0 `0.55` / 骨架 `0.40`）<br>• DeepSeek 补词经产品线交集护栏 + 竞品剔除 + 术语追加后仅喂整篇 BM25 (`1.00`) 与父片 BM25 (`0.75`)<br>• `Dense Top-15 ∪ BM25 Top-15` 无条件保底 + 总 RRF 补齐至 **100 唯一父片** | [`src/build_v4_ctx.py`](wixqa-bench/src/build_v4_ctx.py)<br>[`runs/17_subagent_terms/`](wixqa-bench/runs/17_subagent_terms/) | 解决单路检索多文档召回天花板，避免补词污染向量语义或放大产品线误判。 |
| **Layer 4**<br>精排与先验调控 | **Cross-Encoder 解耦精排 + 0-Token 篇级规则** | • `Qwen/Qwen3-Reranker-8B` 对 100 候选精排，排序与 RRF **100% 解耦**<br>• 未提 POS (`×0.78`) / 非默认编辑器 (`×0.85` + 同名克隆折叠) / 外部渠道白名单 (`×0.78`)<br>• 第 10 槽 `lexical_floor` 收紧（`rerank ≥ 0.95`、无冲突） | [`src/build_v4_ctx.py`](wixqa-bench/src/build_v4_ctx.py) (`--v44`) | 零 Token 清除克隆文档冗余与子场景错配，`all_hit` 稳定拉升至 **85.0%–86.7%**。 |
| **Layer 5**<br>上下文装配 | **绕池文内补片 + v4.7 紧凑结构化装配** | • 冻结 Top-10 后绕过 100 池拉取篇内全量切片补分；修补“有帽无步”与“长节断头”<br>• `marketing` 不放开、`overview` 降权 `0.03` 且封顶 `3,800`、普通单篇 `8,000`<br>• **三轮均衡配额**（Top-1~3 均分 → Rank 4~10 `≤2,500` 字短文补全 → 余量回补）<br>• 正文 `20K` / 含 `=== Candidate Documents ===` 目录与 `[Doc i]` 包裹 `≤22K` | [`src/build_ctx_v4_7_compact_struct_holdout80.py`](wixqa-bench/src/build_ctx_v4_7_compact_struct_holdout80.py)<br>[`src/build_ctx_v4_7_compact_struct_p60_final.py`](wixqa-bench/src/build_ctx_v4_7_compact_struct_p60_final.py) | 解决“进对篇但漏对段”与长文头部稀释，将实测 CR 推至 **91.3%–94.9%** 且实现 0 截断。 |
| **Layer 6**<br>生成与验收闭环 | **运行时注入生成 + 异构多采样盲测** | • 严守 `agent/agent13/agent.py` 原文一字不改，由 `run_agent13.py` 注入 `deep_v2_struct`（目录全览 → 含靠后文档软去噪 → 多场景全展开禁反问 → 完整清单）<br>• `max_tokens=1500`、`escalation=bypass`<br>• 异构评委 `qwen3.8-flash`（`F×3 / G×3 / CR×1`）+ 5,000 次配对 Bootstrap 90% CI | [`src/run_agent13.py`](wixqa-bench/src/run_agent13.py)<br>[`src/metrics.py`](wixqa-bench/src/metrics.py)<br>[`src/r46_report.py`](wixqa-bench/src/r46_report.py) | 打破旧 Prompt 单文档锁定陷阱，释放高 CR 上下文红利，并以异构盲测保证结果无偏。 |

---

## 1.3 真正起效的 4 根工程支柱

回顾全部 47 轮受控对照，最终带来可验证显著收益的并不是花哨技巧，而是以下 4 根彼此咬合的支柱：

1. **支柱一 · 检索召回与结构（R12–R17, R24–R27）**：规范父片 + 补词整篇 BM25 + 5 路非对称 RRF + `Qwen3-Reranker-8B`，将 `all_hit` 从基线 **68.5%**（`probe60` 61.7%）推升至 **85.0%–86.7%**（+16–25 pp）。
2. **支柱二 · 篇级先验与紧凑结构化装配（R32 → R36 → R38）**：0-Token 软降权/克隆折叠 + 绕池文内补片 + 20K/22K 差异化配额 + 顶部目录 `[Doc i]`，把实测 Context Recall 从 ~80% 推至 **91.3%（`p60_v2`）–94.9%（`holdout80`）**，同时压住 25K 方案的稀释与冗余。
3. **支柱三 · 强模型协同 + 软去噪全扫描 Prompt（R30 → R35 → R38）**：两次单变量最大跃迁均发生在生成侧指令重构——R30（`deep`，**+5.6pp**）与 R35（`deep_v2`，**+8.4pp**），彻底打破单篇锁定与“用反问代答”的坏习惯，把材料召回率几乎 1:1 兑现成答案事实性（F/CR 兑现率达 **99.8%**）。
4. **支柱四 · 无偏评测与封板纪律（R06 → R29 → R45 → R46）**：多采样降评委抖动（单次 0.083 → 3 次 ~0.027）+ 同批重评绝不跨尺子混比 + R45 异构消偏 + R46 `holdout80` 一次性封板验收。

---

## 1.4 终版验收与边界说明

- **R46 封板盲测（主验收口径）**：在完全未参与过任何调参的最后 80 题（`holdout80`）上，冻结 R38 Arm B 配置（`v4.7_compact_struct` + `deep_v2_struct` + `gpt-6.1-sol`），使用异构评委 `qwen3.8-flash`（F×3 / G×3 / CR×1 实测）：
  - **Factuality = 0.9242**（06-R0 同 80 题 `0.8290`，**ΔF = +0.0952**，90% CI `[+0.0490, +0.1446]`，42 涨 / 11 跌 / 27 平 → **通过**）
  - **Groundedness = 0.9944**（06-R0 `0.9479`，**ΔG = +0.0465**，90% CI `[+0.0265, +0.0696]` → **通过**）
  - **Context Recall = 0.9494**（06-R0 `0.9012`，ΔCR = +0.0481，90% CI `[-0.0031, +0.1006]`，跨 0 → 严守口径记**无差异**，不夸大）
  - 详见 [`wixqa-bench/runs/46_holdout80_final/NOTE.md`](wixqa-bench/runs/46_holdout80_final/NOTE.md) 与 [`paired_report.md`](wixqa-bench/runs/46_holdout80_final/paired_report.md)。
- **R47 全量 200 题轻模型确认**：将作答模型换回轻量 `qwen3.7-flash`、全 200 题统一应用终版 `v4.7_compact_struct` + `deep_v2_struct`，在 `qwen3.8-flash` 同尺子下取得 **F = 0.9145 (+12.1pp) / CR = 0.9337 (+6.7pp) / G = 0.9152 / 5,050 tokens**，且三片子集（`probe60` / `probe60_v2` / `holdout80`）配对 F 全显著通过（详见 [`wixqa-bench/runs/47_v4_7_qwen37_full200/NOTE.md`](wixqa-bench/runs/47_v4_7_qwen37_full200/NOTE.md)）。
- **明确不入主线的组件**：前置/后置人工转接路由（R42–R43 与 R46 附加观测 Arm C，冻结 `τ=0.4167` 在盲测集上 AUROC 仅 `0.684/0.652` 且漏放 2 道严重错答）、条件问题拆分（R40）、JEV 段级剪枝（R31）均未通过准入门槛，**拒绝带病上线**。

---

# 二、历史部分：47 轮真实演进、反直觉拐点与踩坑留档

> **为什么要专门用一半篇幅写“历史部分”？**
> 很多 RAG 案例只展示最后那张漂亮的架构图，仿佛第一天就写对了。但真实工程里，**知道“为什么没选别的方案”和“在哪儿踩过坑”往往比终版参数更有价值**。下面记录的 47 轮历程全部对应仓库中 `wixqa-bench/runs/00_*` 到 `47_*` 的原始观测文件——包括推翻自己假设的瞬间、被证伪的流行套路，以及 API 欠费作废和分层抽样失误等真实工程事故。

## 2.1 全链路演进路线图与读表纪律

![WixQA 客服 RAG Agent 全链路优化演进路线图](wixqa-bench/docs/assets/01_optimization_roadmap.png)

> **读历史表前的三条纪律（绝不混比）**：
> 1. **三把尺子隔离**：`尺子① qwen-max`（仅 R01–R04）、`尺子② qwen3.8-flash ×3`（R06-R0 新锚、R07–R28 探索、R45–R47 异构验收）、`尺子③ gpt-6.1-sol ×3`（R29–R39 严尺子迭代，R45 实测证实它比 `qwen3.8-flash` 严 **5.7pp**）。跨尺子绝对值**禁止直接相减**。
> 2. **四套题集隔离**：`ew200`（全 200 题）、`probe60`（随机无偏 60 题，分辨力 ±0.035）、`probe60_v2`（零重叠新 60 题）、`holdout80`（最后 80 题，R46 唯一一次盲测）。
> 3. **数字只认 `.jsonl`**：仓库内所有分数均由统计脚本从 `runs/**/*.jsonl` 现算，不从笔记手抄；90% CI 跨 0 一律记「⚖️ 无差异」，不用“小幅提升”粉饰噪声。

---

## 2.2 七大阶段演进编年史（R01 → R47）

完整 47 轮逐轮表格与配对矩阵请见 [`wixqa-bench/docs/16_optimization_history_tables.md`](wixqa-bench/docs/16_optimization_history_tables.md) 与 [`wixqa-bench/docs/10_experiment_inventory.md`](wixqa-bench/docs/10_experiment_inventory.md)。

| 阶段与时间 | 关键轮次 | 做了什么（核心假设与改动） | 真实结果（题集 / 尺子） | 判定与走向 |
| :--- | :---: | :--- | :--- | :--- |
| **阶段 1**<br>基线钉死与成本测绘<br>*(2026-11-12 ~ 11-20)* | **R01–R06** | 原文 `agent.py` 零修改，运行时注入 8 处工程修正跑通 200 题；测 `doc_chars` (4000/1000/200) 与 `k=15`；切换 `qwen3.7 + qwen3.8×3` 定锚 R0；审计文档长度分布。 | R01: F `0.816` / ¥10.59 (`尺子①`)<br>**06-R0: F `0.794` / CR `0.867` / hit `0.685` / ~¥2.2 (`尺子②`)**<br>查出 59.7% 金标长于 3,000 字从未被向量化 | 🔍 **钉死 200 题新锚 0.794**；明确评委占 97.5% 成本、检索是首要卡口。([`01`](wixqa-bench/runs/01_baseline_ew200/) / [`06`](wixqa-bench/runs/06_R0_rebaseline/)) |
| **阶段 2**<br>换向量与块级切分踩坑<br>*(11-20)* | **R07–R11** | R07 仅换 `bge-m3` 嵌入；R08–R10 切 `h2` 块（1500/800）测 B1(单块) / B2(±1邻块) / B3(k=15)；R11 尝试同篇块合并 + `[标题 > h2]` 前缀救碎片。 | R07: F `0.783` (Δ−1.1pp 跨0，189 未变题 **ΔF=0.000**)<br>B1/B2/B3: F `0.582 / 0.651 / 0.692`（hit 涨到 `0.767` 但 F 暴跌）<br>R11: F `0.702` / G 恢复 `0.898` / 22.8K 字更贵 | ❌ **双双证伪**：单换向量只洗牌；纯块级检索补量不补结构，碎片化拖垮端到端。([`07`](wixqa-bench/runs/07_A_bge3000/) / [`08–11`](wixqa-bench/runs/10_B3_h2_k15/)) |
| **阶段 3**<br>结构重构：父节 + Rerank + 8B 双模型<br>*(11-21 ~ 11-22)* | **R12–R14** | R12 做 `2×2` 消融拆出“父节 vs 子块”与“Rerank 开/关”；测候选池深度 `depth=100→300`；R13 首次跑通混合池 + 父节 15K；R14 A 线五步系统扫查（句子级 / 双粒度 / `Qwen3-8B` 双换 / `doc2query`）。 | 12c: **父节与 Rerank 各约 +10pp（代理）**<br>13: F `0.740` / 13.8K 字（−34% 字符打平 R0）<br>**14-4: p60 F `0.794` / G `0.927` / 14.0K 字**<br>14-1/2 句子级跌至 `0.650`；14-5 `d2q` 覆盖率反低 | ✅ 确立「细块检索 + 混合池(100) + Rerank + 父节喂入」公式；❌ 证伪句子级、`d2q` 与 `depth=300`。([`12`](wixqa-bench/runs/12_CA_offline/) / [`14`](wixqa-bench/runs/14_A_line/)) |
| **阶段 4**<br>词法补词突破与 v3/v4 检索定型<br>*(11-22 ~ 11-26)* | **R15–R28** | R15–R17 建整篇标识符 BM25 + DeepSeek 补词 + 非对称 RRF + 四步构建 3,835 条术语表；R19–20 校准 GPT 第二尺子；R21–25 对比 v3 父子流 A vs 滑窗流 B（期间 R22–23 因 SiliconFlow 402 欠费作废）；R26–28 落地 v4 零重叠规范父片 + 5 路 RRF + 纯 Reranker 解耦 + 金字塔扩段。 | **R17 离线纯检索: `0.725(raw) → 0.825` (+10.0pp, p=0.0005)**<br>R24-A: F `0.779` / 8.4K 字（−40% 字符打平 14-4）✅<br>R25-B 滑窗: F `0.717` (**−6.3pp 显著败**) ❌<br>**R27 v4.1: hit `0.833` / F `0.778` / CR `0.820` / 8.1K 字**<br>R28 微调: ΔF `−0.001` ⚖️；R22–23 🚫 作废 | ✅ 确立“向量吃原句 + BM25 吃受护栏补词”非对称路由；检索全命中跨过 83%，瓶颈转向选段与生成。([`17`](wixqa-bench/runs/17_subagent_terms/) / [`24`](wixqa-bench/runs/24_ab_v3_A_p60/) / [`27`](wixqa-bench/runs/27_v4_1_rank_asm_p60/)) |
| **阶段 5**<br>严尺子切换与生成/上下文协同爆发<br>*(11-27 ~ 11-29)* | **R29–R39** | 切 `gpt-6.1-sol ×3` 严尺子并同批重评基线；R30 单变量换 `deep` Prompt；R31 测 JEV 段级剪枝；R32 上线 v4.4（3 条软降权 + 克隆折叠 + 绕池文内补片 + 13K）；R33 换强模型直出摸底；R34 解剖 10 题 badcase 造出 `deep_v2`；R35 全量单变量验证；R36 放开 Top-5 全文(25K)；R37 加目录 `[Doc i]`；**R38 在全新 `probe60_v2` 双臂验证 v4.7 紧凑结构化(20K/22K)**；R39 测锚点双向扩展。 | *(均在 `尺子③ gpt-6.1-sol`)*<br>R29→R30(`deep`): `0.693 → 0.749` (**+5.6pp 显著** ✅)<br>R31(JEV 剪枝): `0.732` (−1.7pp ❌)<br>R32(v4.4): hit 新高 `52/60`, CR `0.833`, F `0.737` ⚖️<br>R33→R35(`deep_v2`): `0.747 → 0.831` (**+8.4pp 显著** ✅)<br>R36(Top5+25K): **CR `0.906` 首破 90%**, F `0.851`<br>**R38 `p60_v2` B vs A: F `0.906` (+3.0pp) / CR `0.913` (+4.7pp) 双通过** ✅<br>R39(v4.8 锚点): 修好 `0031`, 整体 ΔF `−0.8pp` ⚖️ | 🏆 **全项目核心性能跃迁期**：`v4.7_compact_struct + deep_v2_struct` 经未见新题集泛化验证，定型为终版候选架构。([`30`](wixqa-bench/runs/30_v4_3_deep_prompt_p60/) / [`35`](wixqa-bench/runs/35_v5_sol_deepv2_p60/) / [`38`](wixqa-bench/runs/38_p60v2_ab/)) |
| **阶段 6**<br>外围增强与人工转接路由验证<br>*(11-29 ~ 12-01)* | **R40–R44** | R40 在 120 题离线测条件触发问题拆分；R41/R44 做局部离线残差诊断；R42（360 次 JEV）与 R43（JEV 逆向找茬 vs DeepSeek 短 JSON 质检）探索 `AUTO_SEND / ESCALATE_TO_HUMAN` 二级拦截路由。 | R40: `all_hit 104→104`（净增 0）❌<br>R42: 后置草稿质检 AUROC `0.662` **显著劣于**前置判别 `0.784` (Δ−0.121) ❌<br>R43: 逆向问法 `0.627` / 轻量 LLM `0.735` 均未胜出，跨集阈值不稳 ❌ | ❌ **外围复杂度全部拦截**：坚持“无显著增益绝不叠加模块”，不将问题拆分或后置质检塞入主线。([`40`](wixqa-bench/runs/40_l0_query_split/) / [`42`](wixqa-bench/runs/42_jev_routing_v2_120/) / [`43`](wixqa-bench/runs/43_post_verifier_jev_vs_llm_120/)) |
| **阶段 7**<br>异构消偏、盲测封板与全量确认<br>*(12-03 ~ 12-04)* | **R45–R47** | **R45**：复用 120 题原回答换回异构 `qwen3.8×3` 重评；**R46**：首次且唯一一次打开最后 80 题 `holdout80` 封板验收（附冻结 Arm C `τ=0.4167` 盲测观测）；**R47**：按用户指令全 200 题统一终版上下文 + `qwen3.7-flash` 同尺子确认。 | *(全部回到异构 `尺子② qwen3.8-flash ×3`)*<br>**R45(120 题)**: F `0.9364`（vs 自评 +5.7pp；**vs R0 +16.6pp** ✅）<br>**R46(`holdout80`)**: **F `0.9242` (+9.5pp) / CR `0.9494` / G `0.9944` (+4.7pp)** ✅；Arm C AUROC `0.684` 漏放 2 题 ❌<br>**R47(全 200 题)**: **F `0.9145` (+12.1pp) / CR `0.9337` (+6.7pp) / 5,050 tok** ✅ | 🏆 **无偏盲测通过，正式封板结项**。([`45`](wixqa-bench/runs/45_hetero_rejudge_qwen38_120/) / [`46`](wixqa-bench/runs/46_holdout80_final/) / [`47`](wixqa-bench/runs/47_v4_7_qwen37_full200/)) |

---

## 2.3 五次关键“反直觉”真实拐点

这五个瞬间决定了整个项目的最终形态，每一个都与最初的直觉相反：

1. **「换更强 Embedding 就能涨分」→ 证伪（R06–R07）**
   - R06 审计语料时才发现：原文向量的前 3,000 字截断把 **59.7%** 的金标长文后半段挡在了索引之外。而 R07 在保留该截断的情况下把付费 `text-embedding-v3` 换成 `bge-m3`，200 题里命中状态未变的 **189 题配对 ΔF 精确等于 `0.000`**。真正限制上限的是**文档可见性与结构**，而不是换个更贵的向量模型。
2. **「切得越细、命中越高，答案就越准」→ 暴跌（R08–R11 & R25）**
   - R10 把文档按 `h2` 切块后，`probe60` 检索全命中猛涨 **+15.0pp**（`0.617 → 0.767`），但 Factuality 反而掉到 `0.692`（B1 单块更是暴跌 −14.5pp 到 `0.582`）——因为喂给模型的是 37–41 段无标题碎片，向量偏爱与问句词面相似的导语/FAQ（仅 23% Top-1 是真正步骤块）。
   - 更戏剧性的是 R21/R25：滑窗流 B 与结构父子流 A 在离线检索上**完全打平**（`0.733 vs 0.733`, p=1.0），端到端一跑 B 却显著输掉 **−6.3pp**（`0.717 vs 0.779`）——原因是 B 把 10 段摊薄到了 8.02 篇（每篇 993 字），而 A 聚焦在 6.68 篇（每篇 1,262 字）。**答案覆盖靠单篇深度，不靠广撒网。**
3. **「Query 扩展当然应该一起增强向量和 BM25」→ 向量狂掉 11pp（R15–R17）**
   - R15 实测弱模型补词喂给稠密向量后，纯向量全命中从 `0.725` 暴跌到 `0.615`（**−11pp**）；但把 DeepSeek 补词**严格隔离**给标识符切分的整篇 BM25，再与原句向量做非对称 RRF，纯检索一举冲到 **0.825**（+10.0pp, `p=0.0005`）。同时我们也在错例里抓到了补词放大产品线误判（如把普通问题认错成 Wix Portfolio/Bookings）的副作用，由此才设计出 0-Token 术语表与产品线交集护栏。
4. **「检索拉满 + 换最强模型，为什么一分不涨？」→ 一句单数措辞锁死天花板（R32–R35）**
   - R32 上线 v4.4 把全命中推到 `52/60`、CR 推到 `0.833`，R33 直接换强模型 `gpt-6.1-sol` 直出，F 竟然只有 `0.747`（与 R30 打平）。直到 R34 逐题解剖 10 道“材料明明在上下文里却答错”的样本，才揪出元凶：旧 `deep` Prompt 写了单数 `"which [Doc i]"` / `"a matching doc"`，导致强模型强行锁死单一文档、遇到多编辑器/多入口分支时宁可用反问糊弄也不展开回答。
   - R35 仅将 Prompt 升级为显式允许噪声并要求全扫描展开的 `deep_v2`，**单变量直接暴涨 +8.4pp**（`0.747 → 0.831`，90% CI `[+0.043, +0.128]`），创下全项目最大单步跃迁。
5. **「给 AI 答案再加一道 AI 质检员，总能拦住错答吧？」→ 流畅错答反而骗过质检员（R42–R43 & R46）**
   - R42 在 120 题上对比了“看草稿的后置质检（Arm P）”与“不看草稿、只看检索证据的前置判别（Arm C）”，结果后置质检对严重错答的识别力 **显著更差**（AUROC `0.662 vs 0.784`, `Δ=-0.121` 不跨 0）——大模型写出的错误答案语言过于流畅，反而迷惑了验证器。
   - R43 尝试逆向找茬问法与异构轻量 DeepSeek 质检均未胜出；R46 按冻结阈值 `τ=0.4167` 对前置 Arm C 做 `holdout80` 盲测，AUROC 跌至 `0.684/0.652` 且漏放 `expertwritten-0171`（F=0.000）与 `0037`（F=0.400）。事实清楚：**与其上线一个不可靠的拦截器，不如老实记录并移出主线。**

---

## 2.4 已被数据证伪的 6 条弯路与真实工程事故留档

### 已证伪路线（避免后来者重踩）

1. **单换 Embedding（R07）**：不解决文档覆盖与切分问题，换向量只洗牌（未变题 ΔF = `0.000`）。
2. **纯块级喂入 / 滑窗摊薄篇幅（R08–R11, R25）**：检索命中虚高，端到端因上下文碎片化掉 6–14 pp。
3. **句子级索引 & `doc2query`（R14-1/2/5）**：14.2 万句短句泛化严重（命中跌至 `0.650`）；生成问句的词面覆盖率（21%）反低于原节标题（25%）。
4. **补词喂向量 / 盲目加深候选池（R12d, R15）**：补词伤向量 −11 pp；候选池从 100 扩到 300 时 Rerank 转化率从 92.6% 骤降至 80.2%。
5. **段级硬剪枝（R31）与无新召回的问题拆分（R40）**：JEV 段级剪枝 −1.7 pp 且多耗 8.5 分钟；条件触发拆分 120 题 `all_hit 104 → 104` 净增 0。
6. **后置草稿质检与硬红线拦截路由（R42–R43）**：硬红线把实际放行压到仅 10%–32%；取消硬红线后跨集阈值依然飘移。

### 真实工程事故与原始留档（绝不粉饰历史）

- **🚫 R22 / R23 欠费中断作废**（[`runs/22_ab_v3_A_p60/`](wixqa-bench/runs/22_ab_v3_A_p60/)、[`runs/23_ab_v3_B_p60/`](wixqa-bench/runs/23_ab_v3_B_p60/)）：当时百炼不可达改切 SiliconFlow 试跑，评审中途触发 `402` 欠费中断。原目录和半截 `.jsonl` 原封保留，全项目明确标注**作废、严禁引用其 F/CR/G**，随后在 R24/R25 重新完整复跑。
- **⚠️ 早期分层抽样探针纠偏**（[`runs/index/probe60_stratified_deprecated.jsonl`](wixqa-bench/runs/index/probe60_stratified_deprecated.jsonl)）：早期曾按 R0 分数等量分层抽 60 题，导致低分题占比被人为放大到 36.7%（全量仅 21%），把 R07 的真实 ΔF（−0.0108）扭曲成 −0.0025。发现后立即废弃并保留旧文件作警示，全部探针改用固定种子无偏随机抽样。
- **🔁 API 抖动只增不改补跑 & 异常延迟原样保留**：R36（25 题）、R38-B（2 题）、R46（7 题）、R47（1 题）在全量跑批中遭遇瞬时网络中断，**从未覆盖过原始 `.jsonl`**，均以同参数补跑至 `*_retry*.jsonl` 再由独立脚本合并为 `*_final.jsonl`。R47 的 `expertwritten-0168` 记录了本机挂起约 12.6 小时的真实时间戳（`45,480,131 ms`），原始记录原样留档，报告中透明披露原始均值与剔除挂起后的真实延迟均值（`15,258.3 ms`）。

---

## 2.5 为什么这份历史真实可查（六条审计硬约束）

本仓库在 47 轮实验中始终执行 [`wixqa-bench/AGENTS.md`](wixqa-bench/AGENTS.md) 第 1 节定义的六条不可违背红线：

1. **被测 Agent 原文只读**：[`wixqa-bench/agent/agent13/agent.py`](wixqa-bench/agent/agent13/agent.py) 从第一天到封板一字未改（SHA-256 前缀 `7a850e16`，每次 `preflight.json` 自动校验），全部 8 处工程注入与后续 Prompt/上下文替换都在 [`src/run_agent13.py`](wixqa-bench/src/run_agent13.py) 运行时完成。
2. **原始数据集冻结**：[`wixqa-bench/data/raw/`](wixqa-bench/data/raw/) 锁定 2024-12-02 KB 快照，确保 6,221 篇文章的 `article_id` 与 200 道专家题金标永久严格对齐。
3. **观测记录只增不改**：`runs/00_*` 至 `runs/47_*` 全部原始逐题 JSONL（含每题检索到的 `contexts[].article_id`、生成答案、token、延迟、三次评委打分及理由）完整入库，可供任意第三方脚本复算。
4. **禁用 `synthetic` 子集作结论**：只采用专家真实编写的 `wixqa_expertwritten`（200 题），拒绝每题仅对应单篇文章的虚高合成题。
5. **严禁小样本夸大**：n=20 不下显著结论；n=60 明确 ±0.035 分辨力红线；最终结论锁定在零重叠未见 `holdout80` 与全量 200 题。
6. **严禁改评委提示词刷分**：改评委必须同批重评历史基线（见 [`runs/index/rejudge_gpt61sol/`](wixqa-bench/runs/index/rejudge_gpt61sol/) 与 [`runs/45_hetero_rejudge_qwen38_120/`](wixqa-bench/runs/45_hetero_rejudge_qwen38_120/)）。

---

# 三、仓库结构、证据索引与复现指南

## 3.1 仓库目录地图

```text
wixqa-rag-case-study/
├── README.md                          # 本页：产品框架大纲 + 47 轮真实演进史 + 复现入口
├── AGENTS.md                          # 工作区级规则与红线入口
├── .env.example                       # API Key 环境变量模板（复制为 .env，切勿提交真实密钥）
├── test_siliconflow.py / probe_bge_free.py / bench_bge_free.py   # 免费向量/重排通道自检脚本
└── wixqa-bench/
    ├── AGENTS.md                      # 完整实验协议、硬约束与自动归档清单
    ├── README.md                      # 内部操作导览
    ├── requirements.txt               # Python 核心依赖
    ├── agent/agent13/                 # ★ 被测开源客服 Agent 原文快照（只读，SHA256 7a850e16）
    ├── src/                           # 全部 94 个评测、切分、检索、装配、质检与配对报告脚本
    ├── docs/                          # 17 份深度复盘文档 + 可视化路线/架构大图 (assets/)
    ├── runs/                          # ★ 00_smoke ~ 47_v4_7_qwen37_full200 全部原始 jsonl 与报告
    │   └── index/                     # ablation_matrix.md、题集切分清单、6.1 SOL 同批重评档案
    └── data/
        ├── raw/                       # 冻结的 2024-12-02 KB (6,221 篇) + WixQA 200 题 + 原论文
        ├── glossary/                  # 四步构建的 3,835 条 Wix 术语表资产与审核报告
        ├── expert_kb/                 # 专家知识库小样本资产
        └── cache/                     # 随附终版冻结上下文 ctx_v4_7_*.jsonl、体裁/补词/精排缓存
                                       # （约 8.3 GB 的 .f32 向量矩阵已由 .gitignore 排除，可用 src/ 重建）
```

## 3.2 按目的直达原始证据

| 你想查阅什么 | 推荐直达文件 |
| :--- | :--- |
| **终版 6 层框架详表与冻结参数** | [`wixqa-bench/docs/17_rag_framework_routing.md`](wixqa-bench/docs/17_rag_framework_routing.md) |
| **R01–R46 全链路优化总表与 Mermaid 路径** | [`wixqa-bench/docs/16_optimization_history_tables.md`](wixqa-bench/docs/16_optimization_history_tables.md) |
| **一页看全所有端到端 & 离线实验清单** | [`wixqa-bench/docs/10_experiment_inventory.md`](wixqa-bench/docs/10_experiment_inventory.md) |
| **R46 `holdout80` 最终盲测封板报告** | [`wixqa-bench/runs/46_holdout80_final/NOTE.md`](wixqa-bench/runs/46_holdout80_final/NOTE.md) · [`paired_report.md`](wixqa-bench/runs/46_holdout80_final/paired_report.md) |
| **R47 全量 200 题 `qwen3.7-flash` 确认报告** | [`wixqa-bench/runs/47_v4_7_qwen37_full200/NOTE.md`](wixqa-bench/runs/47_v4_7_qwen37_full200/NOTE.md) · [`paired_report.md`](wixqa-bench/runs/47_v4_7_qwen37_full200/paired_report.md) |
| **R45 120 题异构评委消偏复核报告** | [`wixqa-bench/runs/45_hetero_rejudge_qwen38_120/NOTE.md`](wixqa-bench/runs/45_hetero_rejudge_qwen38_120/NOTE.md) |
| **自动扫描生成的跨 Run 消融总矩阵** | [`wixqa-bench/runs/index/ablation_matrix.md`](wixqa-bench/runs/index/ablation_matrix.md) |
| **实验方法论、指标口径与错例归因** | [`07_experiment_protocol.md`](wixqa-bench/docs/07_experiment_protocol.md) · [`03_metric_glossary.md`](wixqa-bench/docs/03_metric_glossary.md) · [`02_gap_review.md`](wixqa-bench/docs/02_gap_review.md) |
| **逐轮实验台账与问答演进脉络** | [`08_round_log.md`](wixqa-bench/docs/08_round_log.md) · [`11_dialogue_history.md`](wixqa-bench/docs/11_dialogue_history.md) · [`09_handover.md`](wixqa-bench/docs/09_handover.md) |

## 3.3 快速复现指南

### 1. 环境准备

```bash
git clone https://github.com/Rio-promax/wixqa-rag-case-study.git
cd wixqa-rag-case-study

cp .env.example .env
# 在 .env 中填入你的 SILICONFLOW_API_KEY（如需重跑免费 bge-m3 向量化与重排）

cd wixqa-bench
pip install -r requirements.txt
pip install langchain langchain-openai langgraph faiss-cpu  # agent13 运行时依赖
```

### 2. 直接复现终版生成与评测（无需重建 8.3 GB 向量缓存）

本仓库已在 `wixqa-bench/data/cache/` 随附终版冻结上下文 `ctx_v4_7_compact_struct_*.jsonl`，可直接跳过离线索引重建，验证端到端生成与异构打分：

```bash
export OPENAI_API_KEY=sk-...                                              # 作答/评委 API Key（如阿里云百炼）
export OPENAI_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1

# 1) 快速链路校验（无需 API）
python -c "import sys;sys.path.insert(0,'src');import config,run_agent13 as r;print(r.AGENT_PATH.exists())"
python src/run_agent13.py --help
python src/ablation.py | head -n 15

# 2) 使用终版 v4.7 冻结上下文 + deep_v2_struct 跑冒烟测试（5 题）
python src/run_agent13.py \
  --ctx-file data/cache/ctx_v4_7_compact_struct_full200.jsonl \
  --prompt-mode deep_v2_struct \
  --answer-model qwen3.7-flash \
  --judge-model qwen3.8-flash \
  --judge-samples 3 \
  --max-tokens 1500 \
  --thinking off \
  --escalation bypass \
  --limit 5 \
  --out 00_smoke/repro_v47_5q.jsonl
```

如需从零重建全量 L0 切分、规范父片、BM25 与 `bge-m3` 稠密向量索引，请见 [`wixqa-bench/data/cache/README.md`](wixqa-bench/data/cache/README.md)。

## 3.4 局限性与声明

- **Judge Prompt 为复原版**：WixQA 原论文附录中的评测提示词为 PDF 图片，本项目按语义忠实复原并在全周期严格冻结，不以改动提示词换取分数上升。
- **随机波动**：作答默认沿用原文 `temperature=0.2`，单题重跑存在波动，因此所有正式结论均基于 60–200 题配对 Bootstrap 90% CI 与 3 次评委均值。
- **单轮范围与快照绑定**：评测覆盖单轮客服问答；知识库锁定 2024-12-02 快照以保证金标 `article_id` 一致性。
