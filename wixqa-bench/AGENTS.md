# AGENTS.md — 给扫描这个项目的 AI 的说明书

> 你正在读一个**评测工作夹**，不是普通代码库。先读这一页，再动手。
> 人类导览在 `README.md`；结论与复盘在 `docs/`。

## 0. 一句话

用 WixQA（200 道真人客服题 + 6221 篇 Wix 帮助文章）评测 `500-AI-Agents-Projects/agents/13-customer-support-agent` 的**原文**，记录每题耗时/token/检索内容，并按论文口径打 Factuality / Context Recall。

当前状态：200 题新锚 **R0 = 0.794**（qwen3.7-flash 作答 / qwen3.8-flash×3 评委）。已跑完 A（换 embedding，无差异）、B1/B2/B3（块级喂入，全部不如整篇）、11（块合并，无差异）、12–13（父节 + rerank + 混合池）、14（A 线五步；60 题 F=0.794 / 14,019 字符，未做 200 题确认）、15–16（离线：论文机制验证；DeepSeek 补词后纯检索 0.800）、17（离线：独立 Agent 补词 + 交叉审核，纯检索 **0.825**，较旧方案 +2.5pp 不显著；**未切 held-out**）、术语表四步（3,835 条，core 366，产品线 85，**26 起清洗后 0 Token 接入**）、21（离线 v3 切分 + A/B 检索打平）、**24/25（端到端：A 0.779 / 8,426 字符，与 14-4 打平且字符 −40%；B 0.717，显著更差）**、**26（v4 主线：规范父片 + 整篇 BM25 + Rank-Union + 8.5K；all_hit 0.817 / F 0.738 / 7,982 字符；检索通过、F 未过 24-A）**、**27/28（v4.1/v4.2 两轮 `samples=3` 60 题：F 0.7775 / 0.7764，与 24-A 0.7792 打平且 all_hit 0.833/0.817 领先；两轮之间无差异；保留 27 为 8.5K 档候选）**。22/23 是换尺子试跑（SiliconFlow + 欠费中断），**已作废，不得引用其 F/CR/G**。
**接手时先读 `docs/10_experiment_inventory.md`**（一页看全实验与结论），再读 `docs/11_dialogue_history.md`（逐轮对话与现行口径，只写修复后的版本），最后 `docs/09_handover.md`（下一步）。

> **2026-11-27 新口径（R29–R32）**：评审统一改为 `<wanAPI gpt-6.1-sol>`（F×3 / G×1 / CR×1；R30 为 G×1/`--skip-cr`，CR 复用 R29）；27/14-4/06-R0 已在 `runs/index/rejudge_gpt61sol/*_final.jsonl` 同批重评。R29（v4.3 ctx + default Prompt）60 题：F **0.6931** / CR 0.7867 / all_hit **51/60** / err=0、缺评=0、trunc=0；vs 27/14-4 无差异、vs 06-R0 +0.072（CI 不跨 0）。R30（同 ctx + deep Prompt）F **0.7486** / G 0.876，vs R29 **+0.0556，90% CI [+0.0218,+0.0960] 不跨 0 → R30 胜出**（trunc 3、拒答 0）。R31（v4.3 ctx + JEV 剪枝 + deep Prompt）F **0.7317**，vs R30 ΔF **−0.0169，90% CI [−0.0510,+0.0132] 跨 0 → JEV 无收益，R30 仍为最终胜出配置**（trunc 4）。**6.1 SOL 尺子的 F 不得与旧 qwen3.8 尺子的 F 直接比较。** R32（2026-11-27，v4.4 ctx + `max_tokens=1500` 多变量）离线 5 硬关卡全过（all_hit **52/60**、avg_gold_chars 1,725.5、软复核 1/41 已核对）；端到端 60/60 F **0.7374** / CR 0.8327 / trunc 0，vs R30 ΔF **−0.0112，90% CI [−0.0431,+0.0175] 跨 0 → 无差异**，vs 14-4 +0.0172 CI 跨 0 → 无差异。**未显著胜出，R30 仍为最终胜出配置**；R32 不可拆分归因，holdout140 未开跑，等用户确认。**R33（2026-11-27，v5 强模型直出 + JEV 证据充分性后置路由 probe60 两阶段）**：作答/评委同为 6.1 SOL，F **0.7471** / G **0.9843**（同族自评风险，只作内部上限）；vs R32 +0.010、vs R30 −0.002、vs 14-4 +0.027 的 90% CI 全跨 0 → 无差异，vs 06-R0 +0.126 不跨 0；JEV τ=0.5 Coverage 25% / F@Auto 0.912 / 低分拦截召回 1.000，45 题全标 PARTIAL、INSUFFICIENT 0 题。**R34/R35（2026-11-27，`deep_v2` Prompt 升级）**：R34（n=10 badcase 定向）验证 `deep_v2` 软去噪把 `gpt-6.1-sol` 从 0.448 拉到 0.875（`qwen3.8` B1 反向剔噪+`deep_v2` F 0.820 / G 0.805）。R35（probe60 全量单变量，复用 `ctx_v4_4_p60`、`gpt-6.1-sol` 作答/评委）F **0.8309** / G **0.9893** / trunc 0，vs R33 **+0.0838** `[+0.0430,+0.1278]`（同模型单变量显著通过）、vs R30 **+0.0823** `[+0.0552,+0.1110]`、vs R32 **+0.0935** `[+0.0619,+0.1262]` 均不跨 0；跨模型结论存在同族自评风险待异构评委/qwen3.7 复核，**holdout140 未开跑**。**R36（2026-11-27，`ctx_v4_5` Top-1~5 放开全文 + 25K 封顶；相对 R35 只换 ctx，`gpt-6.1-sol`/`deep_v2` 不变，CR 实测）**：离线 B 类 19 题金标全文覆盖 15/19→19/19、all_hit 52/60、25K 封顶；端到端 60/60（25 题网络中断后同参补跑合并、原文件未覆盖）F **0.8510** / **CR 0.9055（首次实测 >90%）** / G 0.9720，err/缺评/trunc 均 0；ΔCR vs R32 **+0.0728 [+0.0438,+0.1055]** 不跨 0，ΔF vs R32 +0.1136、vs R30 +0.1024 不跨 0，**vs R35 +0.0201 [−0.0162,+0.0539] 跨 0 → F 无差异**，token +23.7%。同族自评风险仍在，不据此改胜出配置，**holdout140 未开跑**。**R37（2026-11-28，`ctx_v4_6_struct_25k` + 中性目录全览 Prompt `deep_v2_struct`，相对 R36 含 2 变量不可拆分归因；CR 实测）**：60/60、err/缺评/trunc 0，F **0.8526** / CR **0.8863** / G **0.9627**，all_hit 52/60、avg 23,301 字符 / 9,827.5 token（R36 8,393.2，+17.1%）；ΔF vs R36 +0.0016 CI 跨 0 → **无差异**，ΔCR vs R36 −0.0192 CI 不跨 0 → **显著下降**（幅度小于 60 题分辨力）；vs R35 ΔF +0.0217 CI 跨 0 → 无差异；vs R32/R30/R14-4/06-R0 ΔF 均不跨 0 → **通过**；`0061/0034/0113` 救回、`0027` 未救回，`0079/0106/0107` 长文红利守住。同族自评风险仍在，**不据此改胜出配置**，**holdout140 未开跑**。**R38（2026-11-29，全新 `probe60_v2` 60 题、与 probe60 零重叠）**：Arm A（v4.4 ctx + `deep_v2`）F **0.8756** / CR **0.8657** / 7,096 token；Arm B（v4.7 紧凑结构化 + `deep_v2_struct`）F **0.9058** / CR **0.9125** / 8,727.7 token；双臂 all_hit 52/60、retrieval_recall 0.8917、trunc/err/缺评 0。ΔF **+0.0302 [+0.0045,+0.0582]**、ΔCR **+0.0468 [+0.0098,+0.0853]** 不跨 0 → **双通过但为弱通过**（ΔF 下界小于 n=60 分辨力）；token +23.0%。B 含 ctx+Prompt 2 变量不可拆分归因，同族自评风险仍在；**剩余 80 题严格未开跑**。**R39（2026-11-29，同 `probe60_v2` 上相对 Arm B 仅换 ctx：v4.7→v4.8 锚点双向扩展，Prompt/模型/评委/参数全冻结，CR 实测）**：60/60、err/空答/缺评/trunc 0、all_hit 52/60；F **0.8976** / CR **0.9270** / G **0.9917** / 8,720.9 token。ΔF **−0.0082 [−0.0375,+0.0193]**、ΔCR **+0.0145 [−0.0072,+0.0392]** 均跨 0 → **F/CR 无差异**，Δtoken −6.8（−0.1%）持平；定向 `0031` F 0.617→1.000 / CR 0.50→1.00 **修复成立**，`0195` +0.013 未显著。同族自评风险仍在，**不替换胜出配置**；**剩余 80 题严格未开跑**。**R40（2026-11-29，L0 离线：probe60 + probe60_v2 共 120 题，条件触发问题拆分）**：两批 v4.4 原问检索同配置重建复现 104/120；A/B all_hit **104→104**、retrieval_recall **0.8972→0.9014**（+0.0042，95% CI [0.0000,+0.0125] 跨 0）、正文金标篇次 **139→140**；触发 14/120、28 次本地子问题检索、0 付费 API；原全命中组回退 0，8/9 变化题无正文证据增量，唯一状态翻转 `0081` zero→partial。**未达最小升级条件，暂缓进 L1**；剩余 80 题仍未参与。**R42（2026-11-30，L0 机制：升级版 JEV 二级人工通路，probe60 + probe60_v2 共 120 题，只调 JEV 360 次）**：2 题冒烟 score/choice/criteria-noul 全通过，三臂 120/120；AUROC(F<0.7) P **0.688** / C **0.741** / S **0.682**，F<0.5 为 0.662 / **0.784** / 0.725，P−C 严重错答 ΔAUROC −0.1213 `[-0.2042,-0.0367]` 不跨 0；B 类默认点 P 0/6、C 2/6、S 4/6。**后置草稿质检未优于前置对照**，硬红线致实际放行仅 10%–32%，折外选模板多为 score_only → **不冻结阈值、不进 80 题盲测**；胜出配置不变，剩余 80 题未触碰。**R43（2026-11-30，L0/L1 机制：只做答后验证拦截，冻结同一 120 题，JEV 逆向找茬 J2 vs 异构 DeepSeek-V4.1-Flash 短 JSON 质检 L1，对照 R42 Arm P score_only，取消硬红线使实际放行 == 目标 Coverage）**：冒烟 0076 缺陷分 0.93 < 0027 1.58、L1 JSON 2/2；两臂 120/120。AUROC(F<0.7) P **0.7419** / J2 0.6343 / L1 0.6160，F<0.5 为 P **0.7851** / J2 0.6265 / L1 0.7354，J2−P 严重错答 ΔAUROC **−0.1586 [−0.3236,−0.0051]** 不跨 0；80% 点三方 F@Auto 0.899/0.890/0.889、低分拦截 6/16/5/16/4/16 且均漏 `0196/0126/0183`；L1 默认点 12/16 但仅 37.5% 放行，双向跨集阈值不稳；成本 $0.318/$0.307/$0.186。**逆向问法未提升、轻量 LLM 未胜出 → 不冻结阈值、不进 80 题盲测**；胜出配置不变，剩余 80 题严格未触碰。**R45（2026-12-03，120 题异构评委复核 + Arm C 连续分阈值重标定）**：复用 R37/R38-B 原回答，只换 `qwen3.8-flash` F×3/G×1（`--skip-cr --keep-cr`），120/120 无缺评。未见同族自评虚高，反而证实两尺子存在系统性松紧差：异构 F **0.9364** vs `gpt-6.1-sol` 自评 0.8792，ΔF **+0.0572 [+0.0402,+0.0762]** 不跨 0（`gpt-6.1-sol` 尺子更严 5.7pp）；G Δ+0.0063 跨 0。同尺子下终版 vs 06-R0 ΔF **+0.1661 [+0.1233,+0.2143]**、ΔG **+0.0965 [+0.0674,+0.1264]** 不跨 0 → 净增益通过；CR 复用 0.8994。Arm C 用异构真实 F 重标、取消硬红线：AUROC **0.871/0.870**，候选 τ **0.4167**（全量 80% Coverage，F@Auto 0.9604），但双向跨集 τ 0.3967–0.4300、放行率偏离 ±6.7pp、`0126/0196` 全点严重漏放 → **不冻结阈值**；跑完即停，剩余 80 题未触碰，等用户确认。**R46（2026-12-03，用户确认后执行剩余 80 题一次性最终盲测，已封板）**：`holdout80` n=80（与 probe60/probe60_v2 交集 0、全在 06-R0）；冻结 R38 Arm B 的 v4.7_compact_struct ctx（20K 正文 / 22K effective，max body 20,000 / effective 21,371、all_hit 68/80）+ `deep_v2_struct` + `gpt-6.1-sol` 作答，主验收评委 `qwen3.8-flash` **F×3/G×3/CR×1**；7 题网络中断同参补跑合并 `_final.jsonl`（原文件未覆盖）。主线 F **0.9242** / CR **0.9494** / G **0.9944**，同尺子 vs 06-R0 ΔF **+0.0952 [+0.0490,+0.1446]**、ΔG **+0.0465 [+0.0265,+0.0696]** 不跨 0 → 通过，ΔCR +0.0481 CI 跨 0 → 无差异。附加 Arm C 按用户冻结 τ=**0.4167**（取消硬红线）盲测：AUROC 0.684/0.652、Coverage 76.2%、F@Auto 0.9527、严重漏放 `0171/0037`；**τ 不调、终版配置不改、80 题只跑一次、归档即封板结项**。**R47（2026-12-03/04，用户新增全 200 题同尺子确认）**：三片统一终版 `v4.7_compact_struct`（probe60 按 Top-3 终版规则补建、p60v2/holdout80 复用终版缓存），`deep_v2_struct` + `qwen3.7-flash` 作答（mt1500 / thinking off / bypass），`qwen3.8-flash` F×3/G×1/CR×1 实测；200/200（1 题同参补跑合并）、err/缺评/trunc 0。F **0.9145** / CR **0.9337** / G **0.9152**、all_hit 172/200、avg 5,049.6 token；同尺子 vs 06-R0 ΔF **+0.1207 [+0.0891,+0.1520]**、ΔCR **+0.0670 [+0.0315,+0.1025]** 不跨 0 → 通过，ΔG 跨 0 → 无差异；三片 F 配对全通过。相对 06-R0 含 ctx+Prompt+作答模型多变量不可拆分归因，**不推翻 R46 封板**；`0168` 题延迟含本机约 12.6 小时系统挂起（剔除后 avg 15,258 ms）。

## 1. 硬约束（违反会让历史结果不可比）

1. **不要修改 `agent/agent13/agent.py`。** 它是仓库原文快照（sha256 前缀 `7a850e16`），所有改动都在 `src/run_agent13.py` 里运行时注入。改了原文，`agent_src_sha` 字段就失去意义。
2. **不要覆盖 `runs/` 下已有的 jsonl。** 那是观测记录，不是缓存。新实验开新目录。
3. **不要改 `data/raw/`。** KB 是 2024-12-02 快照，换一份 `article_ids` 全对不上。
4. **不要用 `synthetic` 子集下"优化有效"的结论。** 每题只对应一篇文章，分数天然虚高。
5. **不要在 n=20 上宣称"显著提升"。** 20 题均值的最小可辨差异约 0.045。
6. **不要为了让分数好看去改 judge prompt。** 那是改尺子。改尺子必须同时重跑旧配置。

## 2. 目录地图

```
wixqa-bench/
├── AGENTS.md                  本文件。AI 入口
├── README.md                  人类入口：结论、导航、快速开始
├── requirements.txt           langchain / langgraph / faiss / openai
├── agent/                     被测对象（只读）
│   └── agent13/
│       ├── agent.py           ★ 仓库原文，禁止修改
│       ├── README.md          原仓库说明
│       ├── metadata.yaml      原仓库元数据
│       ├── requirements.txt   原仓库依赖
│       └── .env.example       原仓库 env 样例
├── src/                       评测代码（可改）
│   ├── run_agent13.py         ★ 主入口：读原文 → 注入 → 跑题 → 打分
│   ├── config.py              路径与默认值（ROOT/data/runs）
│   ├── corpus.py              KB/QA 加载、切块、BM25/dense/RRF 离线检索
│   ├── metrics.py             F / CR / G / F1 / BLEU / ROUGE 与 judge prompt
│   ├── report.py              单次 run → markdown 报告
│   ├── ablation.py            扫全部 run → 对照矩阵
│   ├── chunk_h2.py / build_ca_chunks.py / build_sent_index.py / build_d2q_chunks.py  切分与索引
│   ├── embed_bge_m3.py / embed_ca1.py / build_qvec.py        向量化
│   ├── eval_emb_offline.py / eval_ca_offline.py / eval_sent_offline.py  离线评估
│   ├── probe_dense.py / probe_rerank*.py / probe_hybrid_pool.py  检索 / 重排 / 池子探针
│   ├── build_ctx_hybrid.py    离线上下文 → `--ctx-file`
│   ├── build_ctx_top5_25k.py  R36：v4.4 冻结 Top-10 + Top5 放开全文 + 25K 封顶（只增不删）
│   ├── r36_report.py          R36：补跑合并 + 现算指标/配对/B 类明细 → paired_report.md
│   ├── build_ctx_v4_6_struct_25k.py  R37：冻结 Top-10 + 标题目录/[Doc i] 包裹 + 去 ID 泄漏 + 25K 封顶
│   ├── r37_report.py          R37：主 run（必要时合并补跑）+ 现算主指标/配对/定向追踪 → paired_report.md + metrics.json
│   ├── build_ctx_v4_7_compact_struct_p60v2.py  R38：在 v4.4-p60v2 之上构建 20K 正文 / 22K effective 的 v4.7 紧凑结构化 ctx
│   ├── r38_report.py          R38：双臂补跑合并 + 现算主指标/配对(B−A)/成本 → paired_report.md + metrics.json
│   ├── build_ctx_v4_8_anchor_struct_p60v2.py  R39：取消 overview 降权 + 短导语/锚点双向扩展替代前缀截断（新缓存，只读复用）
│   ├── r39_report.py          R39：主 run（必要时合并补跑）+ 现算主指标/配对 vs v4.7/v4.4 + 定向追踪 → paired_report.md + metrics.json
│   ├── eval_jev_routing_v2.py R42：升级版 JEV 二级路由三臂（P/C/S）离线调用 + 折外评估 + 报告；只新增、不改 jev_client.py
│   ├── eval_post_verifier_120.py R43：后置验证拦截对比（JEV 逆向问法 J2 + 异构轻量 LLM 质检 L1，120 题），三方配对报告；只新增
│   ├── r45_preflight.py / r45_report.py  R45：跑前断言 + 异构评委复核配对报告 + Arm C 连续分阈值标定；只新增
│   ├── r46_preflight.py / r46_armc_holdout80.py / r46_merge_answers.py / r46_qc.py / r46_report.py
│   │                          R46：holdout80 跑前断言 + 冻结 Arm C JEV + 同参补跑合并 + 质检 + 配对报告；只新增
│   ├── build_ctx_v4_7_compact_struct_holdout80.py  R46：按 R38 Arm B 规则为 holdout80 离线构建 v4.7 ctx（新缓存）
│   ├── build_ctx_v4_7_compact_struct_p60_final.py / r47_preflight.py / r47_merge_answers.py / r47_qc.py / r47_report.py
│   │                          R47：probe60 按终版 Top-3 补建 + 全 200 题上下文合并/断言 + 补跑合并 + 质检 + 配对/分片报告；只新增
│   ├── bm25_index.py          整篇 BM25（标识符切分）的构建 / 加载 / 评测
│   ├── exp_paper3.py          15：论文三条机制的离线实验（expand / e1–e5）
│   ├── exp_deepseek_terms.py  16：DeepSeek 补词对照
│   ├── build_doctype.py       6,221 篇文档类型先验（DeepSeek）；与 KB 原生 article_type 正交
│   ├── exp_subagent_terms.py  17：独立 Agent 补词（先回忆标题再出词，可重跑）
│   ├── review_subagent_terms.py  17：补词复核（口径复算：合规/词级指标/六臂对比）
│   ├── review17_ablation.py   17：消融、McNemar、分层、标题复现率
│   ├── build_glossary.py      术语表四步构建（candidates → clean → classify → review）
│   ├── gen_section_questions.py / rejudge_missing.py          问句生成 / 补评
│   ├── run_eval.py            legacy：早期自写复刻版（主流程不依赖）
│   └── agent_adapter.py       legacy：上面的适配层
├── data/                      内置数据（只读，109 MB）
│   ├── raw/
│   │   ├── wix_kb_corpus.jsonl        6221 篇知识库（52 MB）
│   │   ├── wixqa_expertwritten.jsonl  200 题主考卷
│   │   ├── wixqa_paper.txt            论文正文（基线数字来源）
│   │   └── wixqa_paper.pdf            论文原文
│   └── cache/                 可再生成的向量/切块/检索矩阵
│   └── glossary/              术语表产物（candidates→clean→typed→REVIEW），是资产不是缓存，可再生成
├── runs/                      每一次实验一个目录，只增不改
│   ├── 00_smoke/              链路冒烟（1 题、5 题）
│   ├── 01_baseline_ew200/     ★ 200 题基线 + 报告（旧尺子锚 0.816）
│   ├── 02_ablation/           doc_chars 三档 + 原生切分
│   ├── 03_model_compare/      作答模型对照 + k=10/15 + 20 题旧配置
│   ├── 04_new_config_20q/     新配置 20 题 + 前 20 题问答页
│   ├── 05_badcase_review/     bad case 复盘页（HTML）
│   ├── 06_R0_rebaseline/      ★ 200 题新锚 0.794
│   ├── 07_A_bge3000/          A 轮：换 bge-m3（200 题）
│   ├── 08_B1_h2_solo/ 09_B2_h2_nb1/ 10_B3_h2_k15/   B1/B2/B3：块级三档（60 题）
│   ├── 11_Amerge_h2_k15/      同篇块合并 + 标题前缀（60 题）
│   ├── 12_CA_offline/         CA / rerank / depth / 混合池的离线对照（200 题）
│   ├── 13_hybrid_sec15k/      父节 15K + 混合池 + rerank 端到端（60 题）
│   ├── 14_A_line/             A 线五步：句子 → 双粒度 → 换模型 → 端到端 → doc2query
│   ├── 15_paper3/             论文机制离线验证 + 池内外逐条诊断
│   ├── 16_deepseek_terms/     DeepSeek 补词对照（纯检索 0.800）
│   ├── 17_subagent_terms/     独立 Agent 补词 + 交叉审核（RRF 0.825，+2.5pp 不显著）
│   ├── 18_window_size/        BM25 索引窗口 600–900 离线对照（200 题）
│   ├── 19_R0_gpt6_20q/        R0 GPT 尺子 20 题小样
│   ├── 20_R0_gpt6_full200/    R0-GPT 200 题第二尺子（F=0.729）
│   ├── 21_ab_v3_offline/      v3 切分 + A/B 离线检索与重排对比（probe60）
│   ├── 22_ab_v3_A_p60/ 23_ab_v3_B_p60/   换尺子试跑，评审中断，**作废**
│   ├── 24_ab_v3_A_p60/ 25_ab_v3_B_p60/   ★ v3 A/B 端到端（百炼尺子，60 题）
│   ├── 26_v4_p60/          ★ v4 主线端到端（规范父片+整篇 BM25+Rank-Union，60 题）
│   ├── 27_v4_1_rank_asm_p60/      ★ v4.1 排序解耦+水位金字塔（60 题，samples=3）
│   ├── 28_v4_2_slice_p60/         ★ v4.2 短文豁免+导语前置（60 题，samples=3）
│   ├── 29_v4_3_p60/               ★ v4.3 ctx + default Prompt（60 题，6.1 SOL 尺子）
│   ├── 30_v4_3_deep_prompt_p60/   ★ 同 ctx + deep Prompt（60 题，vs R29 显著 +0.056）
│   ├── 31_v4_3_jev_p60/          JEV+deep（60 题，F 0.732、vs R30 −0.017 CI 跨 0 → JEV 无收益）
│   ├── 32_v4_4_p60/              ★ v4.4 ctx + deep + mt1500（60 题，F 0.737、vs R30 CI 跨 0 → 无差异；多变量）
│   ├── 33_v5_sol_direct_p60/     ★ v5 强模型直出 + JEV 题级后置路由（probe60 两阶段，F 0.747 自评风险；R30 仍胜出）
│   ├── 34_badcase10_deepv2_b1/   10 题 badcase 定向对照（`deep_v2` × B1 反向剔噪）
│   ├── 35_v5_sol_deepv2_p60/     ★ `gpt-6.1-sol` + `deep_v2` probe60 单变量对照（F 0.8309，vs R33 +0.0838 不跨 0，待异构评委复核）
│   │   └── 6.1 SOL 重评基线: runs/index/rejudge_gpt61sol/*_final.jsonl
│   ├── 36_v4_5_top5_25k_sol_p60/ ★ Top-5 放开全文 + 25K 封顶（probe60，CR 实测 0.9055 首次 >90%；F 0.8510、vs R35 无差异；25 题补跑合并 `_final.jsonl`）
│   ├── 37_v4_6_struct_25k_sol_p60/ ★ 结构化 25K + `deep_v2_struct`（probe60，CR 实测 0.8863；F 0.8526、vs R36 F 无差异但 CR 显著下降；含 2 变量不可拆分；无补跑）
│   ├── 38_p60v2_ab/              ★ 新 60 题双臂对照（Arm A v4.4 vs Arm B v4.7 紧凑结构化；F+CR 双通过弱、token +23%；2 变量不可拆分；B 2 题补跑合并 `_final.jsonl`）
│   │   └── index/probe60_v2.jsonl 位于 runs/index/：seed 20261128 抽 60，与 probe60 交集 0；剩余 80 见 R46
│   ├── 39_v4_8_anchor_struct_p60v2/ ★ v4.8 锚点双向扩展（相对 Arm B 单变量 ctx；F/CR 无差异、token −0.1%；`0031` 修复成立、`0195` +0.013；无补跑）
│   ├── 40_l0_query_split/       ★ 条件触发问题拆分（L0：probe60 + probe60_v2 共 120；all_hit 104→104、recall +0.0042 CI 跨 0、正文金标 +1；0 API；暂缓进 L1）
│   ├── 41_offline_penalty_diag/  ★ 小范围诊断：v4.9（v4.8 锚点 + 降权 0.03）离线产物守住 0031/恢复 0023、0180 仍缺；0056/0181 原模型同输入各 3 次（12 次、无评委）
│   ├── 42_jev_routing_v2_120/     ★ 升级版 JEV 二级人工通路（120 题，只调 JEV 360 次）：P 后置 / C 前置 / S Top-5；三臂 120/120、成本 $0.8635；后置未优于前置，不建议冻结阈值进 80 题盲测
│   ├── 43_post_verifier_jev_vs_llm_120/ ★ 后置验证拦截对比（同 120 题）：J2 JEV 逆向问法 / L1 DeepSeek-V4.1-Flash 短 JSON 质检，对照 R42 P；取消硬红线按连续风险分卡真实 Coverage；两臂 120/120，逆向问法未提升、LLM 未胜出，不进 80 题盲测
│   ├── 44_anchor_preserve_p60v2/  ★ v4.7 命中正文保留 + 锚点邻接扩充（probe60_v2 离线；无正文删除；0031 受 overview 3,800 cap 限制未达7/7）
│   ├── 45_hetero_rejudge_qwen38_120/ ★ 120 题 `qwen3.8-flash`×3 异构评委复核（未见自评虚高，6.1 SOL 尺子比 qwen3.8 严 5.7pp；同尺子 vs 06-R0 ΔF +16.6pp 不跨 0）+ Arm C 连续分阈值重标定（候选 τ=0.4167/80%，跨集不稳不冻结；0 元）
│   ├── 46_holdout80_final/       ★ 最终验收并封板：剩余 80 题只跑一次，R38 Arm B 冻结配置 + `qwen3.8-flash` F×3/G×3/CR×1；F 0.9242 / CR 0.9494 / G 0.9944，vs 06-R0 ΔF +9.5pp、ΔG +4.7pp 不跨 0；Arm C τ=0.4167 盲测不调；7 题补跑合并 `_final.jsonl`
│   │   └── index/holdout80.jsonl  200 题剔除 probe60 + probe60_v2 后剩余 80，与两批交集 0、全部在 06-R0
│   ├── 47_v4_7_qwen37_full200/   ★ 用户新增全 200 题同尺子确认：三片统一 v4.7_compact_struct + `deep_v2_struct` + `qwen3.7-flash` 作答，`qwen3.8-flash` F×3/G×1/CR×1；F 0.9145 / CR 0.9337 / G 0.9152，vs 06-R0 ΔF +12.1pp、ΔCR +6.7pp 不跨 0；多变量不可拆分，不推翻 R46 封板
│   │   缓存：`data/cache/{ctx_v4_7_compact_struct_p60_final.jsonl,ctx_v4_7_compact_struct_full200.jsonl}`（probe60 终版 Top-3 补建 + 全 200 题统一缓存）
│   └── index/ablation_matrix.md  跨 run 汇总表（`python src/ablation.py --out index/ablation_matrix.md`）
├── docs/                      结论层（人写，AI 读）
│   ├── 01_baseline_record.md  首次核实：分数/token/成本
│   ├── 02_gap_review.md       ★ 四类卡口逐题归因
│   ├── 03_metric_glossary.md  指标口径与误读
│   ├── 04_dataset_card.md     数据说明
│   ├── 05_iteration_plan.md   早期 20 题轮次计划（已过时，作历史）
│   ├── 06_chunk_h2_bge_m3.md  h2 切分 + BGE-M3 离线对照
│   ├── 07_experiment_protocol.md ★ 实验协议：成本–精度前沿、三层筛选、坑清单
│   ├── 08_round_log.md        ★ 轮次台账：每轮改了什么、结果、结论
│   ├── 09_handover.md         ★ 交接纪要：问答脉络、结论、下一步
│   ├── 10_experiment_inventory.md ★ 实验清单：所有实验的场景/结果/判定/产物
│   ├── 11_dialogue_history.md      对话史压缩版（R01–R50）
│   ├── 12_chunk_struct_v2.md       结构化切分 v2 规格
│   ├── 13_industrial_rag_reassessment.md ★ 工业级 RAG 设计思考与本项目重评定（2026-11-26）
│   ├── 14_v4_4_spec.md             v4.4 精确修改方案规格书（2026-11-27）
│   ├── 15_v5_industrial_routing_spec.md  v5 强模型直出 + JEV 证据充分性人工路由方案（2026-11-27）
│   ├── 16_optimization_history_tables.md ★ 全链路优化历史路径与纵向总表（R01–R46 封板归档）
│   ├── 17_rag_framework_routing.md       ★ 终版 RAG 系统 6 层框架与全链路路由架构说明
│   └── assets/
│       ├── agent13_graph.mmd             LangGraph 链式视图
│       ├── 01_optimization_roadmap.png    ★ 全链路优化演进路线大图（R01–R46）
│       ├── 02_rag_framework_routing.png   ★ 终版 RAG 框架与全链路路由架构大图
│       └── 03_rag_skeleton_framework.png  ★ 终版 RAG 极简骨架框架图（纯框线演示版）
└── .backup/                   重组前的快照（可删）
```

## 3. 数据契约

每题一条 jsonl（`runs/**/*.jsonl`），关键字段：

```json
{"qid":"expertwritten-0007", "question":"...", "answer":"模型生成",
 "contexts":[{"article_id":"<sha1>","url":"...","text":"喂进 prompt 的正文"}],
 "gold_answer":"专家答案", "gold_article_ids":["<sha1>"], "retrieved_article_ids":["<sha1>"],
 "usage":{"prompt_tokens":1835,"completion_tokens":271,"total_tokens":2106},
 "latency_ms":{"retrieve":214,"generate":2909,"total":3123},
 "prompt_chars":8375,
 "model":"qwen3.7-flash", "judge_model":"qwen3.8-flash", "judge_samples":3,
 "config":{"k":10,"doc_chars":1000,"chunk_mode":"article","agent_src_sha":"3d7a18a6c825"},
 "metrics":{"factuality":0.95,"context_recall":1.0,"groundedness":1.0,
            "f1":0.47,"retrieval_hit":1.0,"retrieval_recall":1.0,"*_reason":"..."}}
```

**`contexts[].article_id` 是命根子**：原版把检索结果 join 成字符串，来源就丢了，Context Recall 无从计算。

## 4. 命令

```bash
cd wixqa-bench
export OPENAI_API_KEY=...      # 阿里云百炼
export OPENAI_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
export HF_ENDPOINT=https://hf-mirror.com   # 仅首次拉数据

python src/run_agent13.py --limit 20 --out 00_smoke/s.jsonl          # 冒烟
python src/run_agent13.py --limit 200 --out 01_baseline_ew200/x.jsonl # 全量
python src/report.py  --path runs/01_baseline_ew200/a13_ew200.jsonl   # 单次报告
python src/ablation.py --out index/ablation_matrix.md                 # 跨 run 矩阵
```

常用自变量：`--k`、`--doc-chars`、`--chunk-mode article|original`、`--answer-model`、`--judge-model`、`--judge-samples`、`--thinking auto|on|off`、`--escalation bypass|on`。

## 5. 新增一次实验的写入规则

### 5.1 跑之前

1. 先读 `docs/07_experiment_protocol.md`：定清楚这轮在 L0/L1/L2 哪一层、通过标准是什么。
2. 建目录 `runs/NN_R<轮次>_<主题>/`（`NN` 顺延）。
3. jsonl 用 `--out NN_R<轮次>_主题/名字.jsonl`，**不要写到 runs 根**。
4. 同目录写 `NOTE.md`，模板见 `docs/08_round_log.md` 顶部。

**只做单变量**：一次改两样，这一轮的 jsonl 就不能进对照矩阵。若确实要跑复合方案，NOTE 里必须写明"本轮含 N 个变量，不可拆分归因"。

### 5.2 跑完之后：自动归档清单（AI 必须主动执行，不等人提醒）

每产生一次实验，**跑完立即**把结果同步到下面每一处；这是硬规则，不是可选动作。任何一处漏写，等于这轮实验对后续接手者不可见。

| # | 位置 | 写什么 | 何时可跳过 |
|---|---|---|---|
| 1 | `runs/NN_*/NOTE.md` | 本轮做了什么、结果表、关卡判定、决定 | 永不 |
| 2 | `docs/10_experiment_inventory.md` | **实验清单**：第 1 节（有 F/CR/G）或第 2 节（离线 L0）加一行；若结论推翻旧判断，同步改第 3/4/5/6 节与第 0 节口径 | 永不 |
| 3 | `docs/08_round_log.md` | 总览表加一行 + 详情段（改了什么、结果、结论） | 永不 |
| 4 | `docs/09_handover.md` | 更新「现在停在哪」/下一步；有新结论则追加一节，并改文件头日期 | 永不 |
| 5 | `runs/index/ablation_matrix.md` | 重跑 `python src/ablation.py --out runs/index/ablation_matrix.md` | 无新端到端 run 时可跳过 |
| 6 | `docs/02_gap_review.md` | 结论并回对应卡口，标"已验证/已否定" | 本轮不针对某类卡口时可跳过 |
| 7 | `AGENTS.md`（本文件）第 0 节 + 目录地图 | 状态行刷新到最新锚点；新增 `runs/NN_*` 目录补进地图；新增 `docs/` 文件补进地图 | 结论与目录都没变时可跳过 |
| 8 | 工作区根 `../README.md` 的「当前结论」段 | 只在**对外结论变化**（新锚、新最好探针、新证伪）时更新当前结论行 | 仅内部机制实验可跳过 |

补充要求：

- **数字以 jsonl 为准，不从 NOTE 抄。** 写入前用脚本现算 F/CR/G/`prompt_chars`/`judge_samples`，再与 NOTE 对齐；不一致时以 jsonl 为准并在 NOTE 标注。
- **先确认题集与评委次数再填表。** 60 题与 200 题、无 `judge_samples` 字段的早期轮与显式 3 次的正式轮，不进同一列比较（见 `10_experiment_inventory.md` 第 0 节）。
- **判定要写「通过 / 失败 / 无差异（CI 跨 0）」之一**，不许用"小幅提升"含糊带过 n=20 的抖动。
- **清单第 4 节「已证伪」和第 6 节「未做/下一步」是活的**：新实验否掉一条，就从「下一步」移除并写进「已证伪」；跑完某条待办，把它从「未做」改成结果。

## 6. 指标红线

| 想说的 | 必须看 | 不能看 |
|---|---|---|
| 答得对不对 | `factuality` | F1、BLEU |
| 材料够不够 | `context_recall` | 跨 `doc_chars` 比较 CR |
| 有没有编 | `groundedness` | — |
| 检索行不行 | `retrieval_recall`、`retrieval_hit` | hit 单项（全命中口径，会假阴性） |

详见 `docs/03_metric_glossary.md`。

## 7. 已知坑

- `src/config.py` 里的 `gpt-4o-mini / bm25 / TOP_K=5 / CHUNK_SIZE=1000` 是**早期脚手架**默认值，`run_agent13.py` 全部显式传参绕过。别拿它推断正式配置。
- 向量恒定取原文前 **3000 字**，与 `--doc-chars` 解耦；否则改 `doc_chars` 会复用错缓存，检索结果会悄悄变。
- `qwen3.x-flash` 默认开思考，脚本自动 `enable_thinking=False`；DeepSeek 需 `thinking: disabled`，否则 `content` 为空。
- 评委抖动：单次 0.083，3 次降到 ~0.027。`--judge-samples 1` 只用于机制排查，不用于结论。
- 原文 `ESCALATION_KEYWORDS` 命中就不调 LLM，默认 `--escalation bypass`，但记录 `would_escalate`。

## 8. 改完代码的验证清单

```bash
python -c "import sys;sys.path.insert(0,'src');import config,run_agent13 as r;print(r.AGENT_PATH.exists())"
python src/run_agent13.py --help
python src/ablation.py | head
```

三条都过，再跑真实实验。
