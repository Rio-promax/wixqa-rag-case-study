"""指标实现。

词重叠指标（F1 / BLEU-4 / ROUGE-1/2）纯 Python，无额外依赖。
两个 LLM 评审指标（Factuality / Context Recall）按 WixQA 论文第 4.3 节的
定义实现：0-1 打分，judge 需要 question + (context) + 生成答案 + gold answer。

⚠️ 论文的 judge prompt 原文在附录 C/D，本文件是根据论文描述复原的近似版本。
若要做正式对比，请用论文原文 prompt 替换 PROMPT_FACTUALITY / PROMPT_CONTEXT_RECALL。
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter

import config as C

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tok(s: str) -> list[str]:
    return _TOKEN_RE.findall((s or "").lower())


# --------------------------------------------------------------------------- #
# 词重叠类
# --------------------------------------------------------------------------- #
def token_f1(pred: str, gold: str) -> float:
    p, g = _tok(pred), _tok(gold)
    if not p or not g:
        return 0.0
    common = Counter(p) & Counter(g)
    overlap = sum(common.values())
    if overlap == 0:
        return 0.0
    precision = overlap / len(p)
    recall = overlap / len(g)
    return 2 * precision * recall / (precision + recall)


def rouge_n(pred: str, gold: str, n: int = 1) -> float:
    p, g = _tok(pred), _tok(gold)
    if len(p) < n or len(g) < n:
        return 0.0

    def grams(x):
        return Counter(tuple(x[i : i + n]) for i in range(len(x) - n + 1))

    pg, gg = grams(p), grams(g)
    overlap = sum((pg & gg).values())
    if overlap == 0:
        return 0.0
    precision = overlap / max(1, sum(pg.values()))
    recall = overlap / max(1, sum(gg.values()))
    return 2 * precision * recall / (precision + recall)


def _ngram_counts(tokens: list[str], n: int) -> Counter:
    return Counter(tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1))


def bleu4_sentence(pred: str, gold: str) -> float:
    """句级 BLEU-4，加一平滑（Chen & Cherry, method 1）。"""
    p, g = _tok(pred), _tok(gold)
    if not p or not g:
        return 0.0
    logs = []
    for n in range(1, 5):
        pc, gc = _ngram_counts(p, n), _ngram_counts(g, n)
        num = sum(min(c, gc.get(gram, 0)) for gram, c in pc.items())
        den = max(1, sum(pc.values()))
        logs.append(math.log((num + 1) / (den + 1)))  # add-1
    bp = 1.0 if len(p) > len(g) else math.exp(1 - len(g) / max(1, len(p)))
    return bp * math.exp(sum(logs) / 4)


def bleu_corpus(preds: list[str], golds: list[str]) -> float:
    """语料级 BLEU-4（跨句累计 n-gram，再统一算 BP），比句级均值更接近论文口径。"""
    total = [0] * 5
    correct = [0] * 5
    hyp_len = ref_len = 0
    for pred, gold in zip(preds, golds):
        p, g = _tok(pred), _tok(gold)
        hyp_len += len(p)
        ref_len += len(g)
        for n in range(1, 5):
            pc, gc = _ngram_counts(p, n), _ngram_counts(g, n)
            correct[n] += sum(min(c, gc.get(gram, 0)) for gram, c in pc.items())
            total[n] += sum(pc.values())
    if hyp_len == 0:
        return 0.0
    logs = [math.log((correct[n] + 1) / (total[n] + 1)) for n in range(1, 5)]
    bp = 1.0 if hyp_len > ref_len else math.exp(1 - ref_len / max(1, hyp_len))
    return bp * math.exp(sum(logs) / 4)


# --------------------------------------------------------------------------- #
# 检索类（WixQA 用 article_ids 当 ground truth）
# --------------------------------------------------------------------------- #
def retrieval_hit(retrieved_ids: list[str], gold_ids: list[str]) -> float:
    """金标文章是否全部被检索到（多文档题必须全覆盖）。"""
    if not gold_ids:
        return 0.0
    return 1.0 if set(gold_ids) <= set(retrieved_ids) else 0.0


def retrieval_recall(retrieved_ids: list[str], gold_ids: list[str]) -> float:
    if not gold_ids:
        return 0.0
    return len(set(gold_ids) & set(retrieved_ids)) / len(set(gold_ids))


# --------------------------------------------------------------------------- #
# LLM 评审
# --------------------------------------------------------------------------- #
PROMPT_FACTUALITY = """You are an evaluation judge. Compare a GENERATED ANSWER with a \
GROUND TRUTH ANSWER for the same customer question.

Question:
{question}

Ground truth answer:
{gold}

Generated answer:
{pred}

Score how accurately the generated answer reflects the essential factual \
information present in the ground truth answer, on a 0-100 integer scale.
- 100 = every essential fact in the ground truth is present and correct
- 50 = about half of the essential facts are covered, or coverage is vague
- 0  = essential facts missing, contradicted, or the answer is a refusal/escalation

Ignore wording, tone, formatting and any extra correct information.
Do not reward length. Only score factual coverage of the ground truth.

Reply with JSON only: {{"score": <int 0-100>, "reason": "<one short sentence>"}}"""

PROMPT_CONTEXT_RECALL = """You are an evaluation judge. Decide whether the RETRIEVED \
CONTEXT contains everything needed to produce the GROUND TRUTH ANSWER.

Question:
{question}

Ground truth answer:
{gold}

Retrieved context:
{context}

First break the ground truth answer into its core informational components. \
Then check how many of them are present in the retrieved context. Ignore any \
extra, non-essential information in the context.

Score on a 0-100 integer scale: 100 = all components present, 0 = none present.

Reply with JSON only: {{"score": <int 0-100>, "reason": "<one short sentence>"}}"""


PROMPT_GROUNDEDNESS = """You are an evaluation judge. Check whether a GENERATED ANSWER \
stays within the RETRIEVED CONTEXT.

Question:
{question}

Retrieved context:
{context}

Generated answer:
{pred}

Factuality-style scores only reward covering the ground truth, so an answer can \
score high while inventing extra conditions, fees, time limits or steps. Your job \
is to catch exactly that.

Score on a 0-100 integer scale:
- 100 = every factual claim in the answer is directly supported by the context
- 50 = the main claims are supported but some details are unsupported or over-specific
- 0   = key claims are unsupported by the context (hallucinated)

Ignore greetings, tone and generic advice. Only judge factual claims about the product.

Reply with JSON only: {{"score": <int 0-100>, "reason": "<one short sentence>"}}"""


def _no_thinking_extra(model: str) -> dict:
    """评委侧思考模式开关：默认关闭，可用 WB_JUDGE_THINKING=on 打开。

    关闭的理由是评委要立刻输出 {"score": ..., "reason": ...}，且每题 7 次自洽；
    开启思考会返回 reasoning_content、按输出价计费并拖慢整轮。
    百炼 qwen3.x 用 enable_thinking（非 OpenAI 标准参数，需走 extra_body）；
    DeepSeek 用 thinking.type=disabled。
    """
    import os

    if os.getenv("WB_JUDGE_THINKING", "").lower() in ("on", "1", "true"):
        return {}
    m = (model or "").lower()
    if "qwen3" in m:  # 含百炼 qwen3.x-flash 与 SiliconFlow 的 Qwen/Qwen3.x
        return {"extra_body": {"enable_thinking": False}}
    if "deepseek" in m:
        return {"extra_body": {"thinking": {"type": "disabled"}}}
    return {}


def _extract_usage(resp) -> dict[str, int]:
    u = getattr(resp, "usage", None)
    if not u:
        return {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    pt = int(getattr(u, "prompt_tokens", None) or (u.get("prompt_tokens") if isinstance(u, dict) else 0) or 0)
    ct = int(getattr(u, "completion_tokens", None) or (u.get("completion_tokens") if isinstance(u, dict) else 0) or 0)
    tt = int(getattr(u, "total_tokens", None) or (u.get("total_tokens") if isinstance(u, dict) else 0) or (pt + ct))
    return {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": tt}


def _add_usage(dst: dict[str, int], src: dict[str, int]) -> None:
    for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
        dst[k] = dst.get(k, 0) + int(src.get(k, 0) or 0)


def _judge(client, prompt: str, model: str = C.JUDGE_MODEL) -> tuple[float | None, str, dict[str, int]]:
    """先试 JSON 模式；网关不支持时退回纯文本解析（qwen 等兼容接口常见）。"""
    extra = _no_thinking_extra(model)
    last: Exception | None = None
    total_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    for use_json in (True, False):
        try:
            kw = {"response_format": {"type": "json_object"}} if use_json else {}
            resp = client.chat.completions.create(
                model=model,
                temperature=0,
                messages=[{"role": "user", "content": prompt}],
                **extra,
                **kw,
            )
            _add_usage(total_usage, _extract_usage(resp))
            raw = (resp.choices[0].message.content or "").strip()
            m = re.search(r"\{.*\}", raw, re.S)
            data = json.loads(m.group(0) if m else raw)
            score = max(0.0, min(100.0, float(data["score"]))) / 100.0
            return score, str(data.get("reason", ""))[:300], total_usage
        except Exception as e:  # noqa: BLE001
            last = e
            continue
    return None, f"judge_error: {type(last).__name__}: {last}", total_usage


def judge_factuality(client, question: str, pred: str, gold: str, model: str = C.JUDGE_MODEL):
    if not gold:
        return None, "no_gold", {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    return _judge(
        client,
        PROMPT_FACTUALITY.format(question=question, gold=gold, pred=pred or "(empty)"),
        model,
    )


def judge_groundedness(client, question: str, pred: str, contexts: list[str], model: str = C.JUDGE_MODEL):
    """补充指标（非论文口径）：答案有没有超出检索内容。"""
    if not pred:
        return None, "empty_answer", {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    ctx = "\n\n---\n\n".join(contexts)[:24000] if contexts else "(no context retrieved)"
    return _judge(
        client,
        PROMPT_GROUNDEDNESS.format(question=question, context=ctx, pred=pred),
        model,
    )


def judge_context_recall(client, question: str, contexts: list[str], gold: str, model: str = C.JUDGE_MODEL):
    if not gold:
        return None, "no_gold", {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    # 上限 24000 字符：k=10 × 4000 字符的 6 千字上下文不会在这里被二次截断
    ctx = "\n\n---\n\n".join(contexts)[:24000] if contexts else "(no context retrieved)"
    return _judge(
        client,
        PROMPT_CONTEXT_RECALL.format(question=question, gold=gold, context=ctx),
        model,
    )


def _overlap_metrics(pred: str, gold: str, rec: dict) -> dict:
    return {
        "f1": round(token_f1(pred, gold), 4),
        "rouge1": round(rouge_n(pred, gold, 1), 4),
        "rouge2": round(rouge_n(pred, gold, 2), 4),
        "bleu4": round(bleu4_sentence(pred, gold), 4),
        "retrieval_hit": retrieval_hit(
            rec.get("retrieved_article_ids", []), rec.get("gold_article_ids", [])
        ),
        "retrieval_recall": round(
            retrieval_recall(rec.get("retrieved_article_ids", []), rec.get("gold_article_ids", [])), 4
        ),
    }


def score_cheap(rec: dict) -> dict:
    """不调 judge 时也能出的指标：词重叠 + 检索命中。"""
    pred, gold = rec.get("answer", ""), rec.get("gold_answer", "")
    return {**rec, "metrics": _overlap_metrics(pred, gold, rec), "judge_model": None}


def _mean_score(fn, n: int):
    """同一 prompt 独立跑 n 次取均值。

    实测（qwen-max，6 题各评两次）单次打分平均绝对差 0.083、最差 0.35，
    也就是单次评审能把一道 0.85 的题打成 0.50。自洽平均是唯一低成本的降噪手段。
    """
    vals, reasons = [], []
    usage_sum = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    for _ in range(max(1, n)):
        v, r, u = fn()
        _add_usage(usage_sum, u)
        if v is not None:
            vals.append(v)
            reasons.append(r)
    if not vals:
        return None, reasons[0] if reasons else "judge_error", usage_sum
    return sum(vals) / len(vals), (reasons[0] if len(set(reasons)) == 1 else f"n={len(vals)}; {reasons[0]}"), usage_sum


def score_item(
    client,
    rec: dict,
    judge_model: str = C.JUDGE_MODEL,
    samples: int = 1,
    g_samples: int | None = None,
    skip_cr: bool = False,
) -> dict:
    """给一条记录补齐所有指标。"""
    pred = rec.get("answer", "")
    gold = rec.get("gold_answer", "")
    ctx_texts = [c["text"] for c in rec.get("contexts", [])]
    gs = samples if g_samples is None else max(1, int(g_samples))
    judge_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    fact, fact_reason, u_f = _mean_score(
        lambda: judge_factuality(client, rec["question"], pred, gold, judge_model), samples
    )
    _add_usage(judge_usage, u_f)

    if skip_cr:
        crec, crec_reason = None, "skipped"
    else:
        crec, crec_reason, u_cr = judge_context_recall(client, rec["question"], ctx_texts, gold, judge_model)
        _add_usage(judge_usage, u_cr)

    gnd, gnd_reason, u_g = _mean_score(
        lambda: judge_groundedness(client, rec["question"], pred, ctx_texts, judge_model), gs
    )
    _add_usage(judge_usage, u_g)

    return {
        **rec,
        "metrics": {
            "factuality": fact,
            "factuality_reason": fact_reason,
            "context_recall": crec,
            "context_recall_reason": crec_reason,
            "groundedness": gnd,
            "groundedness_reason": gnd_reason,
            **_overlap_metrics(pred, gold, rec),
        },
        "judge_model": judge_model,
        "judge_samples": samples,
        "judge_g_samples": gs,
        "judge_skip_cr": bool(skip_cr),
        "judge_usage": judge_usage,
    }
