"""用 **agents/13-customer-support-agent 原文** 跑 WixQA ExpertWritten。

原始文件：agent/agent13/agent.py（仓库原文，一字未改）
本脚本在导入时做运行时注入：读源码 → 替换 → exec 成模块，磁盘上的原文件保持原样。

================================ 为什么这么改 ================================
上一轮 1 题冒烟暴露出 8 处会让指标失真的过程缺陷，逐条对应到这里的改动：

| # | 缺陷（实测） | 不改会怎样 | 这里改成 |
|---|---|---|---|
| 1 | 原文 chunk_size=200 → 39 万块；本机实测 7.8 万块 embedding 跑了 11 分钟没完 | 跑不完 | splitter 设为 10^6，即**整篇成块**（6 千篇 = 6 百次 embedding） |
| 2 | 原文 `k=3`，实测金标文章全命中率仅 **0.43** | 一半以上的题根本没有正确材料 | `--k 10`，实测 0.685；dense 比 bm25 高 16 个点 |
| 3 | 上一版把每篇截到 3000 字符再喂模型 | 金标文章 **57.8% 长于 3000**（均值 4567），答案常常在截断点之后 | 嵌入仍用前 3000 字（复用缓存），**喂进 prompt 的是最多 4000 字正文** |
| 4 | 上一版用 `text in joined` 反查用了哪几篇 | 慢、且会误判；Context Recall 拿到的上下文只有前 400 字 | 包一层 FAISS 直接登记 `similarity_search` 的返回，**原文进记录** |
| 5 | 原文 escalation 关键词含 `charge / refund / billing error / cancel account` | 命中就**不调 LLM**，直接回"已转人工 #12345"，Factuality 必为 0 | 默认 bypass，但**照旧判定并记录** `would_escalate` |
| 6 | 原文 system prompt 写死 "CloudSync Pro"（虚构产品） | 评测 Wix 文档时产品名牛头不对马嘴 | 源码字符串替换为 Wix，**整个 diff 只有这一处** |
| 7 | 上一版只记 total 耗时 | 分不清是检索慢还是生成慢 | 拆 `retrieve_ms / generate_ms` |
| 8 | 上一版 judge 用 qwen-plus 评 qwen-flash | 同族同量级，self-preference 偏差 | judge 换 **qwen-max**，并加一条 `groundedness`（答案是否超出检索内容） |

原文**未改**：图结构 retrieve→check_escalation→generate、system prompt 措辞、
temperature=0.2、max_tokens、单轮 state 结构。

用法（在项目根目录执行，输出落到 runs/ 下）：
    python src/run_agent13.py --limit 20 --out 00_smoke/agent13_20q.jsonl
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import types
from pathlib import Path

import numpy as np

import config as C
import corpus
import metrics

AGENT_PATH = Path(__file__).resolve().parent.parent / "agent" / "agent13" / "agent.py"
EMBED_CHARS = 3000  # 只用于算向量，长文只取开头（标题+导语，足够定位）
DOC_CHARS = 1000  # 喂进 prompt 的正文上限；20 题消融：4000→1000 省 58% prompt token，Factuality 0.883→0.880
PRODUCT_PATCH = ("CloudSync Pro", "Wix")

# 必须继承 langchain 的 Embeddings：langchain_community 的 FAISS 用 isinstance 判断，
# 不是这个类的实例就会被当成"可调用函数"，然后在调 embeddings(texts) 时 TypeError。
from langchain_core.embeddings import Embeddings as _Embeddings  # noqa: E402


class ArticleEmbeddings(_Embeddings):
    """冒充 langchain Embeddings：一篇文章一块 + 分块落盘 + 断点续跑。

    doc_texts  = 喂进 FAISS / prompt 的文本（每篇前 doc_chars 字）
    embed_texts= **未截断的原文**，向量固定取它前 EMBED_CHARS 字。
    两者分开是刻意的：改 --doc-chars 只改喂进 prompt 的长度，不该让
    向量缓存失效、更不该拿 200 字截断文本去复用 3000 字算出来的向量。
    """

    def __init__(self, doc_texts: list[str], embed_texts: list[str],
                 model: str = "text-embedding-v3"):
        self.texts = doc_texts
        self.model = model
        self._idx: dict[str, int] = {}
        self._pref: dict[str, int] = {}  # 兜底：langchain 的 splitter 会 strip，
        for i, t in enumerate(doc_texts):  # page_content 和前缀对不上时按前 120 字找回
            self._idx.setdefault(t, i)
            self._pref.setdefault(t[:120], i)
        self._inputs = [t[:EMBED_CHARS] for t in embed_texts]
        self.cache = C.CACHE_DIR / f"emb13_art_{model}_{len(embed_texts)}_{EMBED_CHARS}.npz"
        self._client = C.make_client()
        self._m = self._build()

    def _build(self) -> np.ndarray:
        if self.cache.exists():
            arr = np.load(self.cache)["v"]
            if arr.shape[0] == len(self._inputs):
                print(f"[embed] 命中缓存 {arr.shape} <- {self.cache.name}")
                return arr
        m = np.zeros((len(self._inputs), 1024), dtype="float32")
        done = 0
        if self.cache.exists():
            old = np.load(self.cache)["v"]
            done = min(old.shape[0], len(self._inputs))
            m[:done] = old[:done]
            print(f"[embed] 续跑，已有 {done}/{len(self._inputs)}")
        t0 = time.time()
        for s in range(done, len(self._inputs), 10):
            batch = self._inputs[s : s + 10]
            r = None
            for attempt in range(5):
                try:
                    r = self._client.embeddings.create(model=self.model, input=batch)
                    break
                except Exception:  # noqa: BLE001
                    if attempt == 4:
                        raise
                    time.sleep(2 * (attempt + 1))
            for k, d in enumerate(r.data):
                m[s + k] = d.embedding
            if (s // 10) % 40 == 0:
                np.savez_compressed(self.cache, v=m[: min(s + 10, len(self._inputs))])
                print(f"  embed {min(s+10, len(self._inputs))}/{len(self._inputs)}", end="\r")
        np.savez_compressed(self.cache, v=m)
        print(f"\n[embed] 完成 {m.shape} 用时 {time.time()-t0:.0f}s -> {self.cache.name}")
        return m

    def embed_documents(self, texts: list[str]) -> list:
        out = []
        for t in texts:
            i = self._idx.get(t)
            if i is None:
                i = self._idx.get(t.strip())
            if i is None:
                i = self._pref.get(t[:120]) or self._pref.get(t.strip()[:120])
            if i is None:
                raise KeyError(f"文章不在索引里：{t[:60]!r}")
            out.append(self._m[i])
        return out

    def embed_query(self, text: str) -> list[float]:
        r = self._client.embeddings.create(model=self.model, input=[text])
        return r.data[0].embedding


class PrecomputedEmbeddings(_Embeddings):
    """读预计算向量（<prefix>.f32 + <prefix>.meta.json），query 走硅基流动 BGE-M3。

    与 ArticleEmbeddings 只差一件事：文章向量不现算，直接从裸 float32 文件读。
    好处是同一份块清单可以跨 run 复用，不会重复烧 embedding 调用，也不会覆盖
    text-embedding-v3 的 npz 缓存（两套向量空间物理隔离）。

    顺序契约：doc_texts 必须与建向量时的块清单同序、同数量。首次调用做首条校验，
    对不上就报错——宁可炸掉，也不把错误的向量静默配到错误的文档上。
    """

    def __init__(self, doc_texts: list[str], vec_prefix: str, model: str = "BAAI/bge-m3"):
        self.texts = doc_texts
        self.model = model
        pref = Path(vec_prefix)
        meta_path = pref.with_suffix(".meta.json")
        f32_path = pref.with_suffix(".f32")
        if not meta_path.exists() or not f32_path.exists():
            raise SystemExit(f"向量文件缺失：{f32_path} 或 {meta_path}")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        n, dim = int(meta["n"]), int(meta["dim"])
        if n != len(doc_texts):
            raise SystemExit(f"向量条数 {n} != 文档数 {len(doc_texts)}（块清单与向量不是同一份）")
        raw = f32_path.read_bytes()
        if len(raw) != n * dim * 4:
            raise SystemExit(f"向量文件大小不符：{len(raw)} != {n * dim * 4}")
        self._m = np.frombuffer(raw, dtype="float32").reshape(n, dim)
        self._pos = 0
        self._checked = False
        self._qcache: dict[str, list[float]] = {}
        qpath = C.CACHE_DIR / "qvec_bge_m3.jsonl"
        if qpath.exists():
            for line in qpath.open(encoding="utf-8"):
                r = json.loads(line)
                self._qcache[r["q"]] = r["v"]
        print(f"[embed] 预计算 {n}×{dim} <- {f32_path.name}（{meta.get('chunks', '?')}）｜query 缓存 {len(self._qcache)} 条")

    def embed_documents(self, texts: list[str]) -> list:
        s, e = self._pos, self._pos + len(texts)
        if e > len(self._m):
            raise SystemExit(f"embed_documents 越界：{s}+{len(texts)} > {len(self._m)}")
        if not self._checked:
            a = (texts[0] or "").strip()[:60]
            b = (self.texts[0] or "").strip()[:60]
            if a != b:
                raise SystemExit(f"顺序校验失败：\n  传入 {a!r}\n  建库 {b!r}")
            self._checked = True
        self._pos = e
        return list(self._m[s:e])

    def embed_query(self, text: str) -> list[float]:
        hit = self._qcache.get(text)
        if hit is not None:
            return hit
        import embed_bge_m3 as E
        vec = E.embed_batch([text], E.load_key(), E.DEFAULT_BASE, self.model)[0]
        self._qcache[text] = vec
        return vec


class ChunkListSplitter:
    """块模式：把预先切好的块清单原样变成 Document（带 article_id / seq）。

    原文 agent.py 会调 splitter.create_documents(kb_texts)。块模式下这里忽略入参、
    按清单顺序返回，保证 Document 顺序与向量文件逐条对齐；metadata 里的
    article_id 是后面算 Context Recall、做邻块扩展的唯一依据。
    """

    def __init__(self, chunks: list[dict]):
        self.chunks = chunks

    def create_documents(self, texts=None):
        from langchain_core.documents import Document

        return [
            Document(
                page_content=c["body"],
                metadata={"article_id": c["article_id"], "seq": c["seq"]},
            )
            for c in self.chunks
        ]


class ChunkSplitterWithMeta:
    """chunk-mode=original 时顶替原文 splitter。

    原文 agent.py 调的是 splitter.create_documents(kb_texts)，收到的参数是
    **文章列表**。这个包装类在内部按 200/20 切开，并给每块挂上 article_id，
    于是 FAISS 返回的 Document 自带 metadata，Context Recall 能追溯到来源文章。
    """

    def __init__(self, article_ids: list[str], chunk_size: int, chunk_overlap: int):
        from langchain_core.documents import Document
        from langchain_text_splitters import RecursiveCharacterTextSplitter

        self.Document = Document
        self.sp = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size, chunk_overlap=chunk_overlap
        )
        self.article_ids = article_ids

    def create_documents(self, texts, metadatas=None):
        out = []
        for aid, txt in zip(self.article_ids, texts):
            for piece in self.sp.split_text(txt):
                out.append(self.Document(page_content=piece, metadata={"article_id": aid}))
        return out


class ChunkEmbeddings(_Embeddings):
    """真·chunk 级检索：每个 200 字窗口独立算向量，缓存按配置签名隔离。

    与 ArticleEmbeddings 的区别：索引单位从「文章」变成「窗口」，
    因此同一篇文章的不同片段会各自参与相似度排序，top-k 里可能出现
    多篇来自同一文章的块 —— 这正是原版切分策略的行为。
    """

    def __init__(self, chunks: list[str], model: str = "text-embedding-v3",
                 signature: str = "", batch: int = 10):  # 百炼 v3 单批硬上限 10，实测 12 即 400
        self.chunks = [c.strip() for c in chunks]
        self.model = model
        self.batch = batch
        self._pos: dict[str, int] = {}
        for i, t in enumerate(self.chunks):
            self._pos.setdefault(t, i)
        self.cache = C.CACHE_DIR / f"emb13_chunk_{model}_{len(chunks)}_{signature}.npz"
        self._client = C.make_client()
        self._m = self._build()

    def _build(self) -> np.ndarray:
        if self.cache.exists():
            arr = np.load(self.cache)["v"]
            if arr.shape[0] == len(self.chunks):
                print(f"[embed] 命中 chunk 缓存 {arr.shape} <- {self.cache.name}")
                return arr
        m = np.zeros((len(self.chunks), 1024), dtype="float32")
        done = 0
        if self.cache.exists():
            old = np.load(self.cache)["v"]
            done = min(old.shape[0], len(self.chunks))
            m[:done] = old[:done]
            print(f"[embed] chunk 续跑，已有 {done}/{len(self.chunks)}")
        t0 = time.time()
        for s in range(done, len(self.chunks), self.batch):
            batch = self.chunks[s : s + self.batch]
            r = None
            for attempt in range(5):
                try:
                    r = self._client.embeddings.create(model=self.model, input=batch)
                    break
                except Exception:  # noqa: BLE001
                    if attempt == 4:
                        raise
                    time.sleep(2 * (attempt + 1))
            for k, d in enumerate(r.data):
                m[s + k] = d.embedding
            if (s // self.batch) % 40 == 0:
                np.savez_compressed(self.cache, v=m[: min(s + self.batch, len(self.chunks))])
                print(f"  chunk embed {min(s+self.batch,len(self.chunks))}/{len(self.chunks)}", end="\r")
        np.savez_compressed(self.cache, v=m)
        print(f"\n[embed] chunk 完成 {m.shape} 用时 {time.time()-t0:.0f}s -> {self.cache.name}")
        return m

    def embed_documents(self, texts: list[str]) -> list:
        out = []
        for t in texts:
            i = self._pos.get(t.strip())
            if i is None:
                raise KeyError(f"chunk 不在索引里：{t[:60]!r}")
            out.append(self._m[i])
        return out

    def embed_query(self, text: str) -> list[float]:
        r = self._client.embeddings.create(model=self.model, input=[text])
        return r.data[0].embedding


def build_chat_class():
    """统计每次 LLM 调用的 token。原版每轮新建 ChatOpenAI，所以必须从类上拦。"""
    from langchain_openai import ChatOpenAI

    log: list[dict] = []

    class TrackingChat(ChatOpenAI):
        def invoke(self, *a, **kw):
            resp = super().invoke(*a, **kw)
            um = getattr(resp, "usage_metadata", None) or {}
            if not um:
                um = (resp.response_metadata or {}).get("token_usage", {}) or {}
            log.append(
                {
                    "prompt_tokens": um.get("input_tokens") or um.get("prompt_tokens") or 0,
                    "completion_tokens": um.get("output_tokens") or um.get("completion_tokens") or 0,
                    # max_tokens 截断时必须能看出来，否则会把"答一半"当成"答错"
                    "finish": (resp.response_metadata or {}).get("finish_reason"),
                }
            )
            return resp

    return TrackingChat, log


DEEP_PROMPT_TARGET = "Be friendly, concise, and solution-focused. If unsure, say so honestly."
DEEP_PROMPT_REPLACE = (
    "First verify which [Doc i] title matches the exact Wix product or editor in the customer's question "
    "(do not mix steps from a different editor). When a matching doc provides concrete steps, UI paths, "
    "or conditions, include all key steps completely without omitting details for brevity. "
    "Be friendly, clear, and solution-focused. If unsure, say so honestly."
)
DEEP_V2_PROMPT_REPLACE = (
    "Note that the provided [Doc 1]..[Doc N] sections are automatically retrieved candidates and may include "
    "irrelevant or only partially relevant documents. "
    "Scan ALL [Doc i] sections (including later ones), ignore irrelevant documents, and rely only on every "
    "document that genuinely matches the customer's question and exact Wix product or editor (never mix steps "
    "from a different editor). "
    "If multiple products, entry points, platforms (e.g., desktop and Wix app), or possible interpretations/causes "
    "are supported by the relevant docs, cover ALL of them clearly by scenario instead of picking only one or "
    "asking a clarifying question in place of giving the solutions. "
    "Include all concrete steps, UI paths, conditions, key feature details, and for troubleshooting include the "
    "full checklist of checks and support escalation guidance from the matching docs—do not skip documented "
    "checks or omit details for brevity. "
    "Rely strictly on the relevant context. Be friendly, clear, and solution-focused. "
    "If none of the documents cover the question, say so honestly."
)
DEEP_V2_STRUCT_PROMPT_REPLACE = (
    "First review the Candidate Documents overview to identify every [Doc i] title that may apply, "
    "then examine each matching document regardless of its position or length before answering. "
    + DEEP_V2_PROMPT_REPLACE
)


def load_original_module(product: str = "Wix", prompt_mode: str = "default") -> tuple[types.ModuleType, str]:
    """读原文 → 只替换产品名（及可选深提示）→ exec。返回 (模块, 实际执行的源码 sha)。"""
    raw = AGENT_PATH.read_text(encoding="utf-8")
    src = raw.replace(PRODUCT_PATCH[0], PRODUCT_PATCH[1]) if product else raw
    prompt_map = {
        "deep": DEEP_PROMPT_REPLACE,
        "deep_v2": DEEP_V2_PROMPT_REPLACE,
        "deep_v2_struct": DEEP_V2_STRUCT_PROMPT_REPLACE,
    }
    if prompt_mode in prompt_map:
        assert DEEP_PROMPT_TARGET in src, "未找到原文 prompt 锚点句"
        src = src.replace(DEEP_PROMPT_TARGET, prompt_map[prompt_mode], 1)
    mod = types.ModuleType("agent13_original")
    mod.__file__ = str(AGENT_PATH)
    # get_type_hints() 会按 __module__ 反查 sys.modules 取全局名字空间，
    # 不注册的话 TypedDict 里的 Annotated 解析不出来（langgraph 建图时报 NameError）
    sys.modules["agent13_original"] = mod
    exec(compile(src, str(AGENT_PATH), "exec"), mod.__dict__)
    return mod, hashlib.sha256(src.encode()).hexdigest()[:12]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--subset", default="expertwritten")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--k", type=int, default=10, help="检索篇数，原文写死 3；实测 k=10/15 无显著差异，取省 token 的 10")
    ap.add_argument("--doc-chars", type=int, default=DOC_CHARS)
    ap.add_argument("--chunk-mode", choices=["article", "original"], default="article",
                    help="article=一篇一块(当前正式配置)；original=原生 200/20 窗口级检索")
    ap.add_argument("--chunk-size", type=int, default=200)
    ap.add_argument("--chunk-overlap", type=int, default=20)
    ap.add_argument("--kb-limit", type=int, default=0,
                    help="只取前 N 篇文章，用于 original 模式小规模验链路；0=全量")
    ap.add_argument("--dump-graph", default="", help="把 LangGraph 的链式视图导出为 mermaid 文件")
    ap.add_argument("--qids-file", default="",
                    help="只跑这个文件里的 qid（每行一个，或 jsonl 带 qid 字段），用于固定探针集")
    ap.add_argument("--ctx-file", default="",
                    help="离线算好的上下文：jsonl，每行 {qid, contexts:[str]}。给了就完全跳过检索")
    ap.add_argument("--embed-backend", choices=["dashscope", "precomputed"], default="dashscope",
                    help="文章向量来源：dashscope=现算并缓存 npz；precomputed=读本地 f32（不覆盖旧缓存）")
    ap.add_argument("--embed-vec", default="",
                    help="precomputed 模式的向量前缀（不带扩展名），需配套 .f32 与 .meta.json")
    ap.add_argument("--chunks", default="",
                    help="块模式：块清单 jsonl（chunk_h2.py 产出）。给了就走块级检索，忽略 --chunk-mode")
    ap.add_argument("--cand", type=int, default=40,
                    help="块模式的候选块数；取 cand 个块后按 article_id 去重，凑够 --k 篇")
    ap.add_argument("--neighbors", type=int, default=0,
                    help="块模式：命中块 ±N 邻块一并喂入（同文章）。0=只喂命中块")
    ap.add_argument("--neighbors-scope", choices=["article", "section"], default="article",
                    help="邻块范围：article=整篇（旧行为）；section=不跨 h2 节")
    ap.add_argument("--dedupe-by", choices=["article", "block"], default="article",
                    help="块模式选单位：article=按篇去重（旧行为）；block=按块取 k 个，不做篇级归一化")
    ap.add_argument("--feed-field", choices=["body", "text"], default="body",
                    help="喂入字段：body=正文（旧行为）；text=带 [篇名 > 节名] 前缀")
    ap.add_argument("--budget", type=int, default=0,
                    help="块模式：喂入总字符预算，0=不限。按检索排名累加，超预算的块跳过")
    ap.add_argument("--feed-mode", choices=["blocks", "articles"], default="blocks",
                    help="块模式喂入形态：blocks=每块一个 Document；articles=同一篇的块合并成一个 Document（带标题前缀）")
    ap.add_argument("--escalation", choices=["bypass", "on"], default="bypass")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--judge-model", default=os.getenv("WB_JUDGE_MODEL", "qwen3.8-flash"))
    ap.add_argument("--judge-base", default=os.getenv("WB_JUDGE_BASE", ""),
                    help="评委端点，留空则用 OPENAI_BASE_URL")
    ap.add_argument("--judge-key", default=os.getenv("WB_JUDGE_KEY", ""),
                    help="评委 key，留空则用 OPENAI_API_KEY")
    ap.add_argument("--answer-model", default=os.getenv("WB_ANSWER_MODEL", "qwen3.7-flash"),
                    help="作答模型；deepseek-* 与 qwen3.x-flash 会自动关闭思考模式")
    ap.add_argument("--answer-base", default=os.getenv("WB_ANSWER_BASE", ""),
                    help="作答端点，留空则用 OPENAI_BASE_URL")
    ap.add_argument("--answer-key", default=os.getenv("WB_ANSWER_KEY", ""),
                    help="作答 key，留空则用 OPENAI_API_KEY")
    ap.add_argument("--prompt-mode", choices=["default", "deep", "deep_v2", "deep_v2_struct"], default="default",
                    help="运行时 System Prompt 注入模式：default=仅换产品名；deep=对齐产品/编辑器+完整保留步骤；deep_v2=全扫描+多场景+甄别无关文档；deep_v2_struct=目录全览+位置无关核对+deep_v2")
    ap.add_argument("--thinking", choices=["auto", "on", "off"], default=os.getenv("WB_THINKING", "auto"),
                    help="auto/off=关闭思考(默认，与历史结果可比)；on=开启思考并放宽 max_tokens，用于测思考模式的影响")
    ap.add_argument("--max-tokens", type=int, default=None,
                    help="作答 max_tokens；留空则沿用既有逻辑（thinking=on 时 max(ANSWER_MAX_TOKENS,4000)，否则 ANSWER_MAX_TOKENS）")
    ap.add_argument("--judge-samples", type=int, default=3,
                    help="Factuality 各评几次取均值。实测单次噪声 0.08，3 次降到 ~0.05")
    ap.add_argument("--g-samples", type=int, default=None,
                    help="Groundedness 评几次取均值，默认同 --judge-samples")
    ap.add_argument("--skip-cr", action="store_true",
                    help="跳过 Context Recall 评审（复用上游 CR 时省 1 次/题评委开销）")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default="00_smoke/agent13_20q.jsonl",
                    help="相对 runs/ 的路径，例如 04_new_config_20q/newcfg_20q.jsonl")
    args = ap.parse_args()

    mod, src_sha = load_original_module(prompt_mode=args.prompt_mode)
    raw_sha = hashlib.sha256(AGENT_PATH.read_bytes()).hexdigest()[:12]
    print(f"[orig] agent.py sha256={raw_sha}  执行版本(产品名替换后)={src_sha}")

    kb = corpus.load_kb()
    ids = list(kb)
    if args.kb_limit:
        ids = ids[: args.kb_limit]
    full_texts = [kb[i]["contents"] for i in ids]

    CHUNKS: list[dict] | None = None
    BY_ARTICLE: dict[str, list[int]] = {}
    if args.chunks:
        CHUNKS = [json.loads(l) for l in Path(args.chunks).open(encoding="utf-8") if l.strip()]
        for i, c in enumerate(CHUNKS):
            BY_ARTICLE.setdefault(c["article_id"], []).append(i)
        texts = [c["body"] for c in CHUNKS]
        print(f"[orig] 块模式：{len(CHUNKS)} 块（{len(BY_ARTICLE)} 篇）| "
              f"cand={args.cand} neighbors={args.neighbors} budget={args.budget or '不限'}")
    elif args.chunk_mode == "article":
        texts = [t[: args.doc_chars].strip() for t in full_texts]
    else:
        texts = full_texts  # 原生切分用全文，不再二次截断
    text_to_idx = {t: i for i, t in enumerate(texts)}
    if not args.chunks:
        print(f"[orig] 知识库 {len(ids)} 篇 | chunk-mode={args.chunk_mode} "
              f"| 单篇上限 {args.doc_chars if args.chunk_mode=='article' else '全文'} | k={args.k}")

    ChatCls, usage_log = build_chat_class()
    ans_model = args.answer_model
    ans_base = (args.answer_base or C.OPENAI_BASE_URL or "").strip() or None
    ans_key = (args.answer_key or C.OPENAI_API_KEY or "").strip() or None
    extra: dict = {}
    m = ans_model.lower()
    think_on = args.thinking == "on"
    # 开启思考时思维链会占用输出预算，必须放宽 max_tokens，否则 content 可能被吃空。
    if args.max_tokens is not None:
        ans_max_tokens = args.max_tokens
    else:
        ans_max_tokens = max(C.ANSWER_MAX_TOKENS, 4000) if think_on else C.ANSWER_MAX_TOKENS
    if think_on:
        if "qwen3." in m and "flash" in m:
            extra["extra_body"] = {"enable_thinking": True}
        # DeepSeek 不传 disabling，让它走默认思考模式
    elif "deepseek" in m:
        # DeepSeek 默认开思考模式：思维链按输出价计费，还会把 max_tokens 吃光导致正文为空。
        # 实测 max_tokens=60 时返回 reasoning=60、content 为空，答案会被静默截断。
        extra["extra_body"] = {"thinking": {"type": "disabled"}}
    elif "qwen3" in m:
        # 百炼 qwen3.7/3.8-flash 与 SiliconFlow 的 Qwen/Qwen3.x 都是 hybrid thinking，默认启用。
        # 关闭只是回到非思考模式；开启不会让 content 为空，但会额外计费、变慢、改变答案口径。
        # 2026-11-26 起条件放宽为 "qwen3"（含 qwen3.8-27b 这类非 flash 命名），对百炼 flash 行为不变。
        extra["extra_body"] = {"enable_thinking": False}
    print(
        f"[orig] 作答模型 {ans_model} @ {ans_base or 'openai-default'} "
        f"思考模式={'开启' if think_on else '关闭'} max_tokens={ans_max_tokens}"
    )
    mod.ChatOpenAI = lambda model=None, **kw: ChatCls(
        model=ans_model,
        base_url=ans_base,
        api_key=ans_key,
        temperature=C.ANSWER_TEMPERATURE,
        max_tokens=ans_max_tokens,
        timeout=120,
        **extra,
    )
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    if CHUNKS is not None:
        # 块模式：检索单位就是块，向量从预计算文件读（块数必须与向量条数一致）。
        if args.embed_backend != "precomputed" or not args.embed_vec:
            raise SystemExit("块模式必须同时给 --embed-backend precomputed 与 --embed-vec")
        emb = PrecomputedEmbeddings(texts, args.embed_vec)
        mod.RecursiveCharacterTextSplitter = lambda **kw: ChunkListSplitter(CHUNKS)
    elif args.chunk_mode == "article":
        # 正式配置：一篇文章 = 一个 chunk（内容仍是前 doc_chars 字）。
        # 向量恒定取原文前 EMBED_CHARS 字，改 doc_chars 不会污染/误用缓存。
        if args.embed_backend == "precomputed":
            if not args.embed_vec:
                raise SystemExit("--embed-backend precomputed 必须同时给 --embed-vec")
            emb = PrecomputedEmbeddings(texts, args.embed_vec)
        else:
            emb = ArticleEmbeddings(texts, full_texts)
        mod.RecursiveCharacterTextSplitter = lambda **kw: RecursiveCharacterTextSplitter(
            chunk_size=10**7, chunk_overlap=0
        )
    else:
        # 原生配置：200/20 窗口级检索，每个窗口独立 embedding。
        splitter = ChunkSplitterWithMeta(ids, args.chunk_size, args.chunk_overlap)
        chunks = [d.page_content for d in splitter.create_documents(texts)]
        sig = f"{len(ids)}_{args.chunk_size}_{args.chunk_overlap}"
        print(f"[orig] 原生切分 {args.chunk_size}/{args.chunk_overlap} -> {len(chunks)} 块"
              f"（全文 {sum(len(t) for t in texts)/1e6:.2f}M 字符）")
        emb = ChunkEmbeddings(chunks, signature=sig)
        mod.RecursiveCharacterTextSplitter = lambda **kw: splitter
    mod.OpenAIEmbeddings = lambda **kw: emb
    mod.load_kb_texts = lambda kb_dir=None: texts
    mod.retrieve_context.kb_texts = texts

    # --- 拦截检索：记录返回的 doc 与耗时，同时把 k 从原文的 3 提到 args.k ---
    RETR: dict = {"k": args.k, "docs": [], "ms": 0.0}
    CTX: dict[str, list[str]] = {}
    CUR: dict[str, str | None] = {"qid": None}
    if args.ctx_file:
        p = Path(args.ctx_file)
        if not p.is_absolute():
            p = C.ROOT / p
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("items"):
                    CTX[r["qid"]] = [(x["article_id"], x["text"]) for x in r["items"]]
                else:
                    CTX[r["qid"]] = [("", t) for t in r["contexts"]]
        print(f"[ctx] 载入 {len(CTX)} 题的离线上下文 -> {p}")
    RealFAISS = mod.FAISS

    class RecordingFAISS:
        def __init__(self, inner):
            self._inner = inner

        @classmethod
        def from_documents(cls, docs, embeddings):
            return cls(RealFAISS.from_documents(docs, embeddings))

        def _chunk_search(self, query: str, k: int):
            """块级检索 → 选 k 个单元 → 邻块扩展 → 预算裁剪。

            --dedupe-by article（默认）：按篇去重，凑够 k 篇（旧行为）。
            --dedupe-by block：按块取 k 个，不做篇级归一化。
            --neighbors-scope section：邻块不跨 h2 节（用 sec_id 判定）。
            --feed-field text：喂带 [篇名 > 节名] 前缀的文本。
            """
            from langchain_core.documents import Document

            cand = self._inner.similarity_search(query, k=max(args.cand, k))
            picked, seen = [], set()
            for d in cand:
                aid = (d.metadata or {}).get("article_id")
                if aid is None:
                    continue
                key = aid if args.dedupe_by == "article" else (aid, d.metadata.get("seq"))
                if key in seen:
                    continue
                seen.add(key)
                picked.append(d)
                if len(picked) >= k:
                    break

            out: list = []
            used = 0
            fed: set[int] = set()
            for d in picked:
                aid = d.metadata["article_id"]
                sibs = BY_ARTICLE[aid]
                pos = next(
                    (j for j, x in enumerate(sibs) if CHUNKS[x]["seq"] == d.metadata["seq"]),
                    None,
                )
                idxs = [sibs[pos]] if pos is not None else []
                if pos is not None:
                    sid = CHUNKS[sibs[pos]].get("sec_id")
                    for dd in range(1, args.neighbors + 1):
                        prev = pos - dd if pos - dd >= 0 else None
                        nxt = pos + dd if pos + dd < len(sibs) else None
                        if args.neighbors_scope == "section" and sid is not None:
                            if prev is not None and CHUNKS[sibs[prev]].get("sec_id") != sid:
                                prev = None
                            if nxt is not None and CHUNKS[sibs[nxt]].get("sec_id") != sid:
                                nxt = None
                        if prev is not None:
                            idxs.insert(0, sibs[prev])
                        if nxt is not None:
                            idxs.append(sibs[nxt])
                if args.feed_mode == "articles":
                    # 同一篇的块合并成一个 Document：标题/节名只出现一次，文章边界显式化。
                    merged = "\n".join(CHUNKS[x][args.feed_field] for x in idxs if x not in fed)
                    if not merged:
                        continue
                    fed.update(idxs)
                    if args.budget and out and used + len(merged) > args.budget:
                        continue
                    out.append(
                        Document(
                            page_content=merged,
                            metadata={"article_id": aid, "seq": d.metadata["seq"]},
                        )
                    )
                    used += len(merged)
                else:
                    for x in idxs:
                        if x in fed:
                            continue
                        page = CHUNKS[x][args.feed_field]
                        if args.budget and out and used + len(page) > args.budget:
                            continue
                        fed.add(x)
                        out.append(
                            Document(
                                page_content=page,
                                metadata={"article_id": aid, "seq": CHUNKS[x]["seq"]},
                            )
                        )
                        used += len(page)
            return out

        def similarity_search(self, query, k=3):
            k = RETR["k"] or k
            t = time.perf_counter()
            override = CTX.get(CUR["qid"]) if CUR["qid"] else None
            if os.environ.get("CTX_DEBUG"):
                print(f"[dbg] qid={CUR['qid']!r} keys={len(CTX)} hit={bool(override)}", flush=True)
            if override:
                from langchain_core.documents import Document

                docs = [Document(page_content=t, metadata={"article_id": a} if a else {}) for a, t in override]
            elif CHUNKS is not None:
                docs = self._chunk_search(query, k)
            else:
                docs = self._inner.similarity_search(query, k=k)
            RETR["ms"] = (time.perf_counter() - t) * 1000
            RETR["docs"] = docs
            return docs

    mod.FAISS = RecordingFAISS

    # --- 拦截升级判定：照旧算，但默认不短路生成 ---
    bypass = args.escalation == "bypass"
    STATUS: dict = {"would_escalate": False}

    def check_escalation(state):
        text = (state["user_input"] or "").lower()
        would = any(kw in text for kw in mod.ESCALATION_KEYWORDS)
        STATUS["would_escalate"] = would
        return {"escalate": False if bypass else would}

    mod.check_escalation = check_escalation
    graph = mod.build_graph()
    if args.dump_graph:
        gp = Path(args.dump_graph)
        gp = gp if gp.is_absolute() else C.ROOT / gp
        gp.parent.mkdir(parents=True, exist_ok=True)
        gp.write_text(graph.get_graph().draw_mermaid(), encoding="utf-8")
        print(f"[graph] LangGraph 链式视图 -> {gp}")

    all_qa = corpus.load_qa(args.subset)
    if args.qids_file:
        keep: list[str] = []
        for line in Path(args.qids_file).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            keep.append(json.loads(line)["qid"] if line.startswith("{") else line)
        idx_of = {r["qid"]: i for i, r in enumerate(all_qa)}
        missing = [k for k in keep if k not in idx_of]
        if missing:
            raise SystemExit(f"qids-file 有 {len(missing)} 个 qid 不在 {args.subset}：{missing[:3]}")
        qa = [all_qa[idx_of[k]] for k in keep]
        print(f"[orig] qids-file 指定 {len(qa)} 题（跳过用 --limit/--offset）")
    else:
        qa = all_qa[args.offset : args.offset + args.limit]
    out_path = C.RUNS_DIR / args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done_qids: set[str] = set()
    if out_path.exists():
        with out_path.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    done_qids.add(json.loads(line)["qid"])
        print(f"[resume] 已存在 {len(done_qids)} 条，跳过")

    recs: list[dict] = []
    with out_path.open("a", encoding="utf-8") as f:
        for i, item in enumerate(qa, 1):
            if item["qid"] in done_qids:
                continue
            usage_log.clear()
            STATUS["would_escalate"] = False
            RETR["docs"], RETR["ms"] = [], 0.0
            CUR["qid"] = item["qid"]
            state = {
                "messages": [],
                "user_input": item["question"],
                "retrieved_context": "",
                "response": "",
                "escalate": False,
            }
            t = time.perf_counter()
            err = ""
            try:
                state = graph.invoke(state)
            except Exception as e:  # noqa: BLE001
                err = f"{type(e).__name__}: {e}"
            total_ms = (time.perf_counter() - t) * 1000
            retr_ms = RETR["ms"]
            gen_ms = max(0.0, total_ms - retr_ms)

            ctx = []
            for d in RETR["docs"]:
                # Document 自带合法 article_id 时优先用它：块模式、原生模式、以及
                # --ctx-file（ctx.jsonl 的 items 带 article_id）都走这条；article 模式
                # 的历史 200 题 run 里 metadata 为空，仍走下面的文本反查，行为不变。
                aid = (d.metadata or {}).get("article_id")
                if aid and aid in kb:
                    ctx.append({"article_id": aid, "url": kb[aid]["url"], "text": d.page_content})
                    continue
                if args.chunk_mode == "original" or CHUNKS is not None:
                    continue
                j = text_to_idx.get(d.page_content)
                if j is None:
                    continue
                ctx.append(
                    {"article_id": ids[j], "url": kb[ids[j]]["url"], "text": d.page_content}
                )
            usage = {
                key: sum(u[key] for u in usage_log)
                for key in ("prompt_tokens", "completion_tokens")
            }
            usage["total_tokens"] = usage["prompt_tokens"] + usage["completion_tokens"]
            finishes = [u.get("finish") for u in usage_log if u.get("finish")]

            rec = {
                "qid": item["qid"],
                "question": item["question"],
                "answer": (state.get("response") or "").strip(),
                "contexts": ctx,
                "retrieved_article_ids": [c["article_id"] for c in ctx],
                "gold_answer": item["answer"],
                "gold_article_ids": item["article_ids"],
                "escalated": bool(state.get("escalate")),
                "would_escalate": STATUS["would_escalate"],
                "escalation_mode": args.escalation,
                "turns": 1,
                "finish_reason": finishes[-1] if finishes else "",
                "truncated": any(f == "length" for f in finishes),
                "usage": usage,
                "latency_ms": {
                    "retrieve": round(retr_ms, 1),
                    "generate": round(gen_ms, 1),
                    "total": round(total_ms, 1),
                },
                "prompt_chars": sum(len(c["text"]) for c in ctx),
                "config": {
                    "k": args.k,
                    "doc_chars": args.doc_chars,
                    "thinking": args.thinking,
                    "max_tokens": ans_max_tokens,
                    "chunk_mode": args.chunk_mode,
                    "chunk_size": args.chunk_size if args.chunk_mode == "original" else None,
                    "chunk_overlap": args.chunk_overlap if args.chunk_mode == "original" else None,
                    "kb_limit": args.kb_limit or None,
                    "embed_backend": args.embed_backend,
                    "embed_vec": Path(args.embed_vec).name if args.embed_vec else None,
                    "chunks": Path(args.chunks).name if args.chunks else None,
                    "cand": args.cand if args.chunks else None,
                    "neighbors": args.neighbors if args.chunks else None,
                    "neighbors_scope": args.neighbors_scope if args.chunks else None,
                    "dedupe_by": args.dedupe_by if args.chunks else None,
                    "feed_field": args.feed_field if args.chunks else None,
                    "feed_mode": args.feed_mode if args.chunks else None,
                    "budget": args.budget or None if args.chunks else None,
                    "retriever": "faiss+"
                                 + (f"bge-m3({Path(args.embed_vec).name})"
                                    if args.embed_backend == "precomputed" else "text-embedding-v3")
                                 + ("/chunks" if args.chunks else "/" + ("article" if args.chunk_mode == "article" else "chunk")),
                    "qids_file": Path(args.qids_file).name if args.qids_file else None,
                    "ctx_file": Path(args.ctx_file).name if args.ctx_file else None,
                    "prompt_mode": args.prompt_mode,
                    "product_patch": f"{PRODUCT_PATCH[0]}->{PRODUCT_PATCH[1]}",
                    "agent_src_sha": src_sha,
                },
                "model": ans_model,
                "model_base": ans_base or "openai-default",
                "thinking": "on" if think_on else ("disabled" if extra else "default"),
                "error": err,
            }
            recs.append(rec)
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            print(
                f"[{i}/{len(qa)}] {'ESC' if rec['escalated'] else ('esc?' if rec['would_escalate'] else '    ')} "
                f"{total_ms:>6.0f}ms (r{retr_ms:.0f}/g{gen_ms:.0f}) {usage['total_tokens']:>5}tok "
                f"ctx={len(ctx)} {len(rec['answer']):>4}c {item['question'][:44]}"
                + (f"  !! {err[:60]}" if err else "")
            )

    # 重跑时把文件里已有的记录也读回来一起评分
    all_recs: dict[str, dict] = {}
    with out_path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                all_recs[r["qid"]] = r
    recs = list(all_recs.values())

    if args.no_judge:
        scored = [metrics.score_cheap(r) for r in recs]
    else:
        from concurrent.futures import ThreadPoolExecutor
        import threading
        from openai import OpenAI

        j_base = (args.judge_base or C.OPENAI_BASE_URL or "").strip() or None
        j_key = (args.judge_key or C.OPENAI_API_KEY or "").strip() or None
        if args.judge_base or args.judge_key:
            client = OpenAI(api_key=j_key, base_url=j_base)
        else:
            client = C.make_client()
        gs = args.judge_samples if args.g_samples is None else args.g_samples
        print(
            f"[judge] {args.judge_model} @ {j_base or 'openai-default'} "
            f"F×{args.judge_samples} G×{gs} CR={'skip' if args.skip_cr else '1'} 并发 {args.workers}"
        )
        lock = threading.Lock()
        cnt = [0]

        def work(r):
            out = metrics.score_item(
                client, r, args.judge_model,
                samples=args.judge_samples, g_samples=args.g_samples, skip_cr=args.skip_cr,
            )
            with lock:
                cnt[0] += 1
                print(f"  judge {cnt[0]}/{len(recs)}", end="\r")
            return out

        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            scored = list(pool.map(work, recs))
        print()

    with out_path.open("w", encoding="utf-8") as f:
        for r in scored:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # ---- 小结 ----
    def avg(vals):
        vals = [v for v in vals if v is not None]
        return sum(vals) / len(vals) if vals else float("nan")

    m = [r["metrics"] for r in scored]
    print(f"\n[summary] n={len(scored)}  err={sum(1 for r in scored if r.get('error'))}")
    if not args.no_judge:
        print(f"  Factuality      {avg([x['factuality'] for x in m]):.3f}")
        print(f"  ContextRecall   {avg([x['context_recall'] for x in m]):.3f}")
        print(f"  Groundedness    {avg([x.get('groundedness') for x in m]):.3f}")
        j_pt = sum((r.get("judge_usage") or {}).get("prompt_tokens", 0) for r in scored)
        j_ct = sum((r.get("judge_usage") or {}).get("completion_tokens", 0) for r in scored)
        print(f"  judge tokens    in={j_pt} out={j_ct} total={j_pt + j_ct}")
    print(f"  retrieval_hit   {avg([x['retrieval_hit'] for x in m]):.3f}")
    print(f"  retrieval_recall{avg([x['retrieval_recall'] for x in m]):.3f}")
    print(f"  F1              {avg([x['f1'] for x in m]):.3f}")
    print(f"  escalated       {sum(1 for r in scored if r['escalated'])}"
          f"  would_escalate {sum(1 for r in scored if r['would_escalate'])}"
          f"  truncated {sum(1 for r in scored if r.get('truncated'))}")
    print(f"  avg tokens      {avg([r['usage']['total_tokens'] for r in scored]):.0f}")
    print(f"  avg latency     {avg([r['latency_ms']['total'] for r in scored]):.0f} ms")
    print(f"\n-> {out_path}")


if __name__ == "__main__":
    main()
