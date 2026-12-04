# 数据说明：这份考卷和它的知识库

> 一句话：**200 道真人客服工单（专家写的答案）+ 6221 篇 Wix 帮助中心文章**，金标是「答案出自哪几篇文章」的 article_id。

## 1. 三个 QA 子集，只有一个能当主考卷

| 子集 | 题数 | 每题金标篇数 | 本地文件 | 能不能当主考卷 |
|---|---:|---|---|---|
| `wixqa_expertwritten` | 200 | 1–3 篇（148/46/6） | `data/raw/wixqa_expertwritten.jsonl` ✅ 已内置 | **能**。这是主考卷 |
| `wixqa_simulated` | 200 | 1 篇 | 需从 HuggingFace 拉 | 参考。用户提问是模拟的 |
| `wixqa_synthetic` | 6221 | 1 篇 | 需从 HuggingFace 拉 | **不能**。每题只对应一篇文章，答案就在那篇里，分数虚高 |

三者的 KB 是**同一份** `wix_kb_corpus`（6221 篇），不是三份独立知识库。因此：
「200 篇论文数据」「Simulated 200」「Synthetic 6221」共用同一个检索池，差别只在题目和答案是谁写的。

> 关于"6221 篇是不是 200 题的二级来源"：不是。6221 是**知识库的篇数**（corpus），200 是**题目数**；200 道题的金标去重后只指向 corpus 里的 **209 篇**（占 3.4%）。两者是「题库 ↔ 资料库」的关系，不是「二级来源」。

## 2. 知识库结构（决定后面所有切分方案）

| 项 | 数值 | 说明 |
|---|---:|---|
| 总篇数 | 6221 | `data/raw/wix_kb_corpus.jsonl`（52 MB） |
| article | 4109 | 正式帮助文档，有操作步骤 |
| feature_request | 2049 | 功能请求，多为「目前不支持……」短答复 |
| known_issue | 63 | 已知故障公告 |
| 正文中位长度 | 1205 字 | `contents` 字段；p90 = 5452 字 |
| 含 `<h2>` 的篇数 | 3723（59.8%） | 共 15303 个 h2，有 h2 的篇中位 3 个 |
| 无 `<h2>` 的篇数 | 2498（40.2%） | 中位 368 字，93.7% ≤1000 字，主体是 feature_request |

字段：

```json
{"id": "<sha1>", "url": "https://support.wix.com/en/article/...",
 "title": "Wix Stores: An Overview of Store Features",
 "article_type": "article | feature_request | known_issue",
 "contents": "已压平的纯文本正文（无 Markdown 标题）",
 "html_content": "<div>...<h2>...</h2>...</div> 原始 HTML，保留标题层级"}
```

**关键事实：`contents` 已经被压平**——段落中位数为 1，0% 的 Markdown 标题。所以按「空行 / 段落」切分拿不到结构，想按小节切只能回到 `html_content` 里解析 `<h2>`。

## 3. 题目字段

```json
{"question": "...", "answer": "专家写的标准操作步骤", "article_ids": ["<sha1>", "<sha1>"]}
```

- `article_ids` 是**检索金标**，也是 `retrieval_hit` / `retrieval_recall` 的唯一依据。
- `answer` **不在知识库里**，只用于评委打分。所以「答案泄漏」不存在。
- 200 题里 148 题单篇金标、46 题 2 篇、6 题 3 篇 → 多文档题占 26%。

## 4. 缓存文件：删了会怎样

| 文件 | 大小 | 内容 | 什么时候失效 |
|---|---:|---|---|
| `data/cache/emb13_art_text-embedding-v3_6221_3000.npz` | 22 MB | 6221 篇文章级向量（固定取原文前 3000 字） | 换 embedding 模型 / 换 KB / 改 `EMBED_CHARS` |
| `data/cache/emb13_chunk_..._2379_150_200_20.npz` | 8 MB | 原生 200/20 窗口切分的块向量（仅 150 篇验证集） | 换切分参数 |
| `data/cache/chunks_1000_150.pkl` | 17 MB | 早期 1000/150 切分的块缓存（`run_eval.py` 遗留） | 早期脚手架专用 |
| `data/cache/retr_scores.npz` | 13 MB | **离线**检索矩阵：200 题 × 6221 篇，键 `bm/dn/hy` | 换 KB 或换题集 |

`retr_scores.npz` 只服务离线消融（BM25 / dense / hybrid × k），没有进正式链路。正式链路是运行时用 FAISS 现算。

## 5. 三个必须知道的坑

1. **KB 是 2024-12-02 的快照。** 换成实时抓取 wix.com，`article_ids` 会对不上，金标失效、评测作废。
2. **`synthetic` 分数不能和 `expertwritten` 比。** 单篇对应，等于开卷考且只给一页书。
3. **40% 的文章没有 h2。** 只按 h2 切会把 2498 篇整体成块；这些篇中位 368 字，本来也不需要切。切分方案必须写成「有 h2 按 h2，无 h2 整篇」的两分支。
