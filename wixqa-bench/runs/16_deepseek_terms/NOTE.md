# 16：DeepSeek-V4.1-Flash 补词对照

> 2026-11-24。目的：验证「补词效果差」是不是 9B 模型的问题，换 DeepSeek 后是否改变结论。
> 纯离线，全 200 题，不产生端到端 jsonl。

## 做法

- 生成模型：`deepseek-ai/DeepSeek-V4.1-Flash`（`enable_thinking=false`，temperature 0）
- prompt：与 15_paper3 完全同一份（冻结，未改一字）
- 题：expertwritten 前 200，同一批金标
- 索引：整篇 BM25（`data/cache/bm25_article_split.pkl`，标识符切分）+ ca1 块向量（BGE-M3）
- 成本：200 次调用，34,950 token，48 秒

## 结果

| 臂 | Qwen3.5-9B | **DeepSeek-V4.1-Flash** | 差 |
|---|---:|---:|---:|
| BM25（整篇 + 切分）+ 补词 | 0.630 | **0.700** | **+0.070** |
| dense + 补词 | 0.615 | **0.735** | **+0.120** |
| dense 原句（基线） | 0.725 | 0.725 | — |
| RRF 非对称（1:1） | 0.745 | **0.800** | **+0.055** |
| RRF 非对称（向量 1.5） | 0.755 | 0.795 | +0.040 |

配对翻转（RRF 1:1 vs dense 原句）：**涨 25 / 跌 10，净 +15 题**。
dense + DS 补词：涨 19 / 跌 17，净 +2（不再是 −28 那种崩法）。

## 结论

1. **“补词伤向量”是模型问题，不是机制问题。** 9B 模型补的是泛化词（Email plan / Pricing），把 query 向量拉平；DeepSeek 补的是专有词（Double Booking / Booking Policies / Service Capacity），向量反而略升。**15_paper3 的 e1 结论需要限定为“弱模型补词会伤 dense”，不能写成通则。**
2. **词法侧提升最大**：0.630 → 0.700，已经接近 dense 单路 0.725。
3. **非对称融合到 0.800**，是目前纯检索（无重排、无父节聚合）口径下的最高值。
4. 权重仍然不该锁死：1:1（0.800）优于向量 1.5（0.795），与 Qwen 时的方向相反。**权重随补词质量变化，必须在 dev 上重选，不能沿用旧值。**

## 池外 16 条：补词救不回尾部

同一批 16 条池外案例，换 DS 补词后重新算名次：

- `0028`：BM25 373 → **67**（进词法前 100）
- `0195` 两篇：BM25 83/48 → **5/3**
- 其余大多仍在 100 名外；`0087/0088/0120/0136` 依旧找不到
- 最终 RRF 前 10：**只有 0195 第 1 篇进（第 4 名）**，其余 15 条仍在 10 名外

结论：补词提升的是**池内题的排序信号**，池外尾部的本质没变——要么金标是次要引用，要么需要多跳。

## 口径警告
- 这是**文章级全命中、无重排、无父节聚合**。不要和 14-3 的 0.755（父节 + Qwen3 rerank + 双换）直接比，链路不同。
- 200 题、单次判定，没做 bootstrap；±0.03 以内不要当结论。
- 补词模型仍可能“知道”Wix 产品名；这不是线上可复现的保证，但比 9B 的泛化词更接近可用。

## 附带产出

- `data/cache/bm25_article_split.pkl` + `.meta.json`：整篇 BM25 索引（44,024 词表，k1=1.5，b=0.75），可 `ArticleBM25.load()` 直接查。
- `data/cache/doctype_deepseek.jsonl`：6,221 篇文章类型先验（howto 2,841 / overview 1,223 / reference 1,096 / troubleshoot 683 / policy 243 / marketing 135）。**尚未接入检索**，只是候选特征。

## 产物

- `data/cache/exp_terms_deepseek_v41.jsonl`（200 条原文，可审计）
- `runs/16_deepseek_terms/results.json`（逐题）
- `src/exp_deepseek_terms.py`、`src/bm25_index.py`、`src/build_doctype.py`
