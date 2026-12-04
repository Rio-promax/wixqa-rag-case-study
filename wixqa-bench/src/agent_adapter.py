"""对 agents/13-customer-support-agent 的忠实移植 + 评测插桩。

原版图结构（线性三节点）：
    retrieve_context → check_escalation → generate_response → END

与原版的差异只有 4 处，每处都是为了能测：
  1. 检索结果保留结构化字段（article_id / url），不再 join 成一个字符串
     —— 否则 Context Recall 无法计算，也没法算检索命中率。
  2. 累加每次 LLM 调用的 usage_metadata，记录分段耗时。
  3. escalation 默认关闭（WB_ESCALATION），但会记录"是否本应触发"。
     原版关键词表含 charge / refund / billing error，WixQA 里大量账单类问题
     会被直接回"已转人工 + 工单号"，答案必然是 0 分。
  4. 每题新建 state，不跨题保留 messages。

其余（system prompt 结构、temperature、k、回答风格要求）与原版保持一致。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import config as C
import corpus

# 原版 agent.py 里的关键词表，一字未改
ESCALATION_KEYWORDS = [
    "refund", "lawsuit", "furious", "fraud", "broken",
    "data loss", "cancel account", "charge", "billing error",
]

SYSTEM_PREAMBLE = (
    "You are a helpful customer support agent for Wix. "
    "Use this knowledge base context to answer accurately:\n"
)
SYSTEM_SUFFIX = "\n\nBe friendly, concise, and solution-focused. If unsure, say so honestly."
# 注意：不要把检索文本塞进 str.format()，文章里常含 { } 代码片段，会抛 KeyError


@dataclass
class RetrievedDoc:
    article_id: str
    url: str
    text: str


@dataclass
class AnswerResult:
    qid: str
    question: str
    answer: str = ""
    contexts: list[RetrievedDoc] = field(default_factory=list)
    gold_answer: str = ""
    gold_article_ids: list[str] = field(default_factory=list)
    escalated: bool = False
    escalation_triggered: bool = False   # 关键词是否命中（即使未启用）
    turns: int = 1
    usage: dict = field(default_factory=dict)
    latency_ms: dict = field(default_factory=dict)
    model: str = ""
    retriever: str = ""
    error: str = ""

    def to_json(self) -> dict:
        return {
            "qid": self.qid,
            "question": self.question,
            "answer": self.answer,
            "contexts": [
                {"article_id": d.article_id, "url": d.url, "text": d.text}
                for d in self.contexts
            ],
            "retrieved_article_ids": self.retrieved_article_ids,
            "gold_answer": self.gold_answer,
            "gold_article_ids": self.gold_article_ids,
            "escalated": self.escalated,
            "escalation_triggered": self.escalation_triggered,
            "turns": self.turns,
            "usage": self.usage,
            "latency_ms": self.latency_ms,
            "model": self.model,
            "retriever": self.retriever,
            "error": self.error,
        }

    @property
    def retrieved_article_ids(self) -> list[str]:
        """按排名去重后的文章 id 列表，用于算 retrieval hit / recall。"""
        seen, out = set(), []
        for d in self.contexts:
            if d.article_id not in seen:
                seen.add(d.article_id)
                out.append(d.article_id)
        return out


def _check_escalation(text: str) -> bool:
    low = text.lower()
    return any(kw in low for kw in ESCALATION_KEYWORDS)


class SupportAgent:
    """一个实例 = 一份索引 + 一个 LLM 客户端，可复用跑整批题。"""

    def __init__(
        self,
        kb: dict[str, dict] | None = None,
        retriever_kind: str = C.RETRIEVER,
        k: int = C.TOP_K,
        model: str = C.ANSWER_MODEL,
        escalation: bool = C.ESCALATION_ENABLED,
    ):
        self.client = C.make_client()
        self.kb = kb or corpus.load_kb()
        self.retriever = corpus.get_retriever(self.kb, retriever_kind, k)
        self.model = model
        self.escalation = escalation

    # ---- node 1：retrieve_context -------------------------------------- #
    def retrieve_context(self, query: str) -> tuple[list[RetrievedDoc], float]:
        t0 = time.perf_counter()
        groups = self.retriever.search_docs(query)  # 按文章聚合，避免 5 个名额被同一篇占满
        docs = [RetrievedDoc(c.article_id, c.url, c.text) for g in groups for c in g]
        return docs, (time.perf_counter() - t0) * 1000

    # ---- node 3：generate_response ------------------------------------- #
    def generate_response(self, question: str, docs: list[RetrievedDoc], escalated: bool):
        if escalated:
            # 原版逻辑：不调 LLM，直接返回工单号
            case_id = abs(hash(question)) % 100000
            return (
                "I understand your concern and I want to make sure this gets the "
                "attention it deserves. I'm connecting you with a senior support "
                f"specialist who can resolve this directly. You'll hear back within "
                f"2 hours. Your case ID is #{case_id}.",
                {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                0.0,
            )

        context = "\n\n".join(d.text for d in docs)
        t0 = time.perf_counter()
        resp = self.client.chat.completions.create(
            model=self.model,
            temperature=C.ANSWER_TEMPERATURE,
            max_tokens=C.ANSWER_MAX_TOKENS,
            messages=[
                {"role": "system", "content": SYSTEM_PREAMBLE + context + SYSTEM_SUFFIX},
                {"role": "user", "content": question},
            ],
        )
        ms = (time.perf_counter() - t0) * 1000
        u = resp.usage
        usage = {
            "prompt_tokens": u.prompt_tokens if u else 0,
            "completion_tokens": u.completion_tokens if u else 0,
            "total_tokens": u.total_tokens if u else 0,
        }
        return (resp.choices[0].message.content or "").strip(), usage, ms

    # ---- 整图执行 ------------------------------------------------------ #
    def answer(self, item: dict) -> AnswerResult:
        t_start = time.perf_counter()
        res = AnswerResult(
            qid=item["qid"],
            question=item["question"],
            gold_answer=item.get("answer", ""),
            gold_article_ids=item.get("article_ids", []),
            model=self.model,
            retriever=self.retriever.name,
        )
        try:
            docs, t_ret = self.retrieve_context(item["question"])
            res.contexts = docs

            triggered = _check_escalation(item["question"])
            res.escalation_triggered = triggered
            res.escalated = bool(triggered and self.escalation)

            text, usage, t_gen = self.generate_response(item["question"], docs, res.escalated)
            res.answer = text
            res.usage = usage
            res.latency_ms = {
                "retrieve": round(t_ret, 1),
                "generate": round(t_gen, 1),
                "total": round((time.perf_counter() - t_start) * 1000, 1),
            }
        except Exception as e:  # noqa: BLE001
            res.error = f"{type(e).__name__}: {e}"
            res.latency_ms = {"total": round((time.perf_counter() - t_start) * 1000, 1)}
        return res
