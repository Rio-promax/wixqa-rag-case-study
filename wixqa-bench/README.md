# WixQA Bench — 用 200 道真题评测 agents/13 客服 Agent

把一个 GitHub 上的开源客服 Agent（`500-AI-Agents-Projects/agents/13-customer-support-agent`）**原文**接到 WixQA 上：批量跑题 → 记录每题耗时/token/检索到的文章 → 按论文口径打 Factuality / Context Recall。

- 被测对象：`agent/agent13/agent.py`（仓库原文，一字未改，运行时注入）
- 考卷：`wixqa_expertwritten` 200 题｜资料库：6221 篇 Wix 帮助文章
- 当前阶段：200 题新锚 **R0 = 0.794**；60 题探针上 A 线（Qwen3 8B 嵌入 + 重排 + 父节 15K）**F = 0.794 / 14,019 字符**，尚未做 200 题确认。8.5K 档 26-v4 的 F 0.738 未超 24-A；27-v4.1（排序解耦 + 水位金字塔）用 `samples=3` 把 F 拉回 **0.7775 / CR 0.820 / 8,059 字符 / all_hit 0.833**，与 24-A（0.7792）打平，28-v4.2 切片微调**无差异**（ΔF −0.0011，CI 跨 0）。瓶颈仍是“选段”，保留 27 为 8.5K 档候选；正式结论仍需 200 题或 held-out。
- 检索侧（离线、无重排）：纯向量 **0.725(raw)** → 补词 + 非对称 RRF **0.825**（p=0.0005）。**尚未切 held-out，不能对外说"提升 10 点"。**
- **接手先读 [`docs/10_experiment_inventory.md`](docs/10_experiment_inventory.md)，再读 [`docs/11_dialogue_history.md`](docs/11_dialogue_history.md)，最后 [`docs/09_handover.md`](docs/09_handover.md)**
- **切分方案已于 2026-11-24 换版并落地**：h2/h4 两级边界 + 300–400 字累积 + 表格三档（整块 / 按行 / 行内切），见 [`docs/12_chunk_struct_v2.md`](docs/12_chunk_struct_v2.md)。实现 `src/chunk_struct.py` 产出 `chunks_struct_v2_t300.jsonl`（48,002 块）与 `t200.jsonl`（54,460 块），已用 bge-m3 嵌入并跑完 200 题纯向量：**全命中 t300 0.735 / t200 0.720，对照 CA1 0.725、h2 0.730；配对净 +1~+2 属噪声**。t300+整篇 RRF 0.745，但 CA1+整篇同为 0.750——**检索层打平，新切分的价值待端到端验证**（12 号 §10.2）。旧方案 [`docs/06_chunk_h2_bge_m3.md`](docs/06_chunk_h2_bge_m3.md) 只作历史对照。

---

## 30 秒结论

1. **能跑通，而且不贵**：200 题 F=**0.816**（论文 GPT-4o 基线 0.83），CR=0.888 反超论文（0.73–0.81），因为喂了 10 篇全文而不是 5 个 chunk。
2. **钱几乎全花在评委上**：200 题共 **10.59 元**，其中评审 10.33 元（97.5%），作答只占 0.26 元。
3. **瓶颈在检索和拼接，不在模型**：金标进 top-10 的 137 题均分 0.847，没进的 63 题 0.746；多文档题全命中率只有 0.346（旧基线口径；17 轮新检索链路上多文档 dense 0.423 / 补词+RRF 0.596），是 `retrieve → generate` 单次检索的结构性上限。

---

## 两个口径别混

| | 历史基线（200 题） | 新配置（20 题抽样，11-13） |
|---|---|---|
| 作答 / 评委 | qwen-flash / qwen-max | **qwen3.7-flash / qwen3.8-flash** |
| 每篇喂入 | 4000 字（20,361 字符） | **1000 字（8,375 字符）** |
| Factuality | **0.816** | 0.756 |
| Context Recall | 0.888 | 0.790 |
| Groundedness | 0.834 | 0.900 |
| F1（词面） | 0.405 | 0.461 |
| 检索全命中 | 0.685 | 0.650（同检索，不变） |
| prompt token/题 | 4,345 | **1,835** |
| 单题成本（含评分） | 0.053 元 | **0.011 元** |
| 200 题推算 | 10.59 元 | **2.18 元（−79%）** |

新配置是**三变量同改**（模型/评委/长度），所以 0.816→0.756 不能归因给任何一项。R0 轮就是来拆这个的。

---

## 目录导航

| 想去哪 | 看什么 |
|---|---|
| 想知道怎么跑 | 本文「快速开始」 |
| 想知道第一次核实的分数/成本 | [`docs/01_baseline_record.md`](docs/01_baseline_record.md) |
| 想知道错在哪、为什么错 | [`docs/02_gap_review.md`](docs/02_gap_review.md) ← 四类卡口逐题归因 |
| 想看懂 CR / F / G / hit | [`docs/03_metric_glossary.md`](docs/03_metric_glossary.md) |
| 想知道数据和金标是什么 | [`docs/04_dataset_card.md`](docs/04_dataset_card.md) |
| **想一页看全所有实验、场景与结论** | [`docs/10_experiment_inventory.md`](docs/10_experiment_inventory.md) ← 实验清单 |
| 想知道下一步改什么 | [`docs/10_experiment_inventory.md`](docs/10_experiment_inventory.md) 第 6 节 + [`docs/09_handover.md`](docs/09_handover.md) 第 14 节（05 是早期计划，已过时） |
| **想知道实验怎么做、怎么判、什么情况砍** | [`docs/07_experiment_protocol.md`](docs/07_experiment_protocol.md) ← 成本–精度前沿 |
| **想知道切分怎么定、为什么这么切、检索验证结果** | [`docs/12_chunk_struct_v2.md`](docs/12_chunk_struct_v2.md) ← 切分方案 v2（2026-11-24 定稿，11-25 补检索结果），含参数、规模、表格三档规则、待定项 |
| **想看每轮改了什么、结果如何** | [`docs/08_round_log.md`](docs/08_round_log.md) ← 轮次台账 |
| **想追问答脉络与现行口径（只写修复后版本）** | [`docs/11_dialogue_history.md`](docs/11_dialogue_history.md) ← R01–R50 |
| 想知道补词做了什么、为什么有效 | [`runs/17_subagent_terms/VERDICT.md`](runs/17_subagent_terms/VERDICT.md)、`ABLATION.md`（消融与显著性） |
| 想知道术语表建到哪、能不能用 | [`data/glossary/REVIEW.md`](data/glossary/REVIEW.md)（现状：3,835 条，core 366，**未接入检索**） |
| 想看某次跑的原始记录 | `runs/NN_*/`（每题一行 jsonl） |
| 想横向对比所有 run | `runs/index/ablation_matrix.md` |
| **换一段对话 / 换人接手，先看这个** | [`docs/09_handover.md`](docs/09_handover.md) ← 这轮对话问过什么、每问的结论 |
| 想让 AI 接手 | [`AGENTS.md`](AGENTS.md) |

代码只有两个入口：`src/run_agent13.py`（跑题+打分）、`src/report.py` / `src/ablation.py`（聚合）。

---

## 快速开始

```bash
cd wixqa-bench
pip install -r requirements.txt

export OPENAI_API_KEY=sk-...          # 阿里云百炼
export OPENAI_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
export WB_ANSWER_MODEL=qwen3.7-flash
export WB_JUDGE_MODEL=qwen3.8-flash
export HF_ENDPOINT=https://hf-mirror.com   # 仅首次拉数据

python src/run_agent13.py --limit 5 --out 00_smoke/s.jsonl          # 冒烟
python src/run_agent13.py --limit 200 --out 01_baseline_ew200/x.jsonl
python src/report.py --path runs/01_baseline_ew200/x.jsonl
python src/ablation.py --out index/ablation_matrix.md
```

断点续跑：同命令重跑会按 `qid` 跳过已完成记录，再对全文件重打分。

主要开关：`--k`（检索篇数）、`--doc-chars`（每篇喂入字符）、`--chunk-mode article|original`、`--answer-model` / `--judge-model`、`--judge-samples`、`--thinking auto|on|off`、`--escalation bypass|on`。

---

## 原文改了哪 8 处（都在 `src/run_agent13.py` 里注入）

| # | 原文 | 不改会怎样 | 现在 |
|---|---|---|---|
| 1 | `chunk_size=200`（39 万块） | embedding 跑不完 | 整篇成块，6221 篇 17 分钟建完 |
| 2 | `k=3` | 金标全命中仅 0.43 | `k=10`，实测 0.685 |
| 3 | 只截 3000 字喂模型 | 57.8% 金标长于 3000，答案在截断点后 | 向量用前 3000 字，喂入可配（默认 1000） |
| 4 | join 后反查来源 | Context Recall 无从计算 | 包一层 FAISS 登记 `article_id` 与原文 |
| 5 | 关键词命中直接转人工 | 7 题（3.5%）必得 0 分 | 默认 bypass，但记录 `would_escalate` |
| 6 | prompt 写死 "CloudSync Pro" | 拿 Wix 文档答却自称别的产品 | 替换为 Wix，**diff 仅此一处** |
| 7 | 只记总耗时 | 分不清检索慢还是生成慢 | 拆 `retrieve / generate` |
| 8 | 单次打分 + 同族评委 | 同题两次差 0.083 | 异族评委 + F/G 各 3 次取均值 |

原文未改：图结构 `retrieve → check_escalation → generate`、prompt 措辞、`temperature=0.2`、单轮 state。

---

## 当前状态

- ✅ 200 题基线已冻结（`runs/01_baseline_ew200/`）；R0 新锚 0.794（`runs/06_R0_rebaseline/`）
- ✅ 换 embedding（A）、块级三档（B1/B2/B3）、块合并（11）已跑完，结论见实验清单
- ✅ 父节 + rerank + 混合池（12/13）与 A 线五步（14）已跑完；60 题最好 0.794 / 14,019 字符
- ✅ 论文三机制验证（15）、补词模型对照（16）、独立 Agent 补词 + 交叉审核（17）已跑完；检索侧 0.825（**未切 held-out**）
- ✅ 术语表四步构建完成（3,835 条，core 366，产品线 85 条），**未接入检索**
- ⏭ **下一步**：先切 held-out（120 开发 / 80 测试），再把 0.825 接重排跑 200 题；见 `docs/10_experiment_inventory.md` 第 6 节

---

## 局限

- judge prompt 是**复原版**（论文附录在 PDF 里是图片），语义对齐但不是原文。
- `temperature=0.2`，同题重跑 F 波动约 ±0.04；0.816 与论文 0.83 的差在这个量级内，**不要解读成谁更好**。
- 只测单轮；原文 `main()` 的多轮累积未覆盖。
- KB 快照 2024-12-02，换实时抓取则金标失效。
- `synthetic` 子集每题只对应一篇文章，分数虚高，不能当主考卷。
