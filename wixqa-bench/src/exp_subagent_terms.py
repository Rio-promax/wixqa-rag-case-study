"""17_subagent_terms：LLM 只读问题、生成 Wix 专有词，供 BM25 关键词检索使用。

设计要点（详见 runs/17_subagent_terms/NOTE.md）：
- 每题一次 chat 调用，输入只有 question 字段，不含知识库/金标/检索结果
- temperature=0，enable_thinking=false
- 输出 "Wix 文章标题式的短语 + 同义术语"，再机械去掉"已经出现在问题里"的冗余词
- 产物 runs/17_subagent_terms/terms.jsonl 每行一题，expanded = 补词 + " " + 原句

用法：
    python src/exp_subagent_terms.py            # 跑完剩下的题（可断点续跑）
    python src/exp_subagent_terms.py --limit 20 # 小规模试跑
    python src/exp_subagent_terms.py --check    # 只做自检，不发请求
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from bm25_index import ArticleBM25, tokenize_split  # noqa: E402

RAW = ROOT / "data" / "raw"
OUT = ROOT / "runs" / "17_subagent_terms"
TERMS_FILE = OUT / "terms.jsonl"
STATS_FILE = OUT / "run_stats.json"
CHECK_FILE = OUT / "selfcheck.json"
ENV = ROOT.parent / ".env"

CHAT_URL = "https://api.siliconflow.cn/v1/chat/completions"
MODEL = "deepseek-ai/DeepSeek-V4.1-Flash"
N_WORKERS = 8
MAX_TERMS = 14

SYSTEM_PROMPT = (
    "You generate search terms for the Wix Help Center support site. "
    "You know exactly how Wix names its products, features and help articles. "
    "You answer with a bare comma-separated list of terms and nothing else."
)

USER_TEMPLATE = """A user typed the question below into the Wix Help Center search box.

Question: {q}

First think of the exact title of the Wix help article that answers this question (Wix titles look like "Wix Stores: Creating Automatic Discounts" or "Wix Editor: Fixing Spacing and Alignment Issues"). Then output the search terms that make a keyword (BM25, bag-of-words) search retrieve that article: the content words of that title, the official name of the feature the user described informally, plus the synonyms and jargon the article body probably uses.

Rules:
- One line, 10-14 terms, comma-separated. No numbering, no quotes, no explanation.
- Each term is 1-3 words. Prefer exact Wix product names (Wix Bookings, Wix Stores, Wix Payments), feature names, interface labels, plan names, error codes.
- Give the vocabulary that is MISSING from the question. Do not repeat words already in the question.
- For actions use the -ing form Wix uses in article titles (Adding, Deleting, Connecting, Setting Up, Hiding, Sorting).
- Add the plural form as a separate term when the article likely uses it (coupon, coupons).
- Never output generic words: wix, site, website, page, account, settings, option, feature, help, article, support, problem, issue, how, can, do, my, use, get."""


# --------------------------------------------------------------------------- #
# 基础
# --------------------------------------------------------------------------- #
def read_jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    return [json.loads(l) for l in p.open(encoding="utf-8") if l.strip()]


def load_key() -> str:
    key = os.environ.get("SILICONFLOW_API_KEY")
    if key:
        return key
    for line in ENV.read_text(encoding="utf-8").splitlines():
        if line.startswith("SILICONFLOW_API_KEY="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("未找到 SILICONFLOW_API_KEY")


BULLET = re.compile(r"^\s*(?:[-*•·–—]|\d{1,2}[.)])\s*")


def parse_terms(raw: str, max_terms: int = MAX_TERMS) -> list[str]:
    """把模型输出切词；容忍编号、引号、项目符号、多余换行。"""
    out: list[str] = []
    seen: set[str] = set()
    for part in re.split(r"[,\n;、]+", raw.replace("，", ",")):
        t = BULLET.sub("", part.strip())
        t = t.strip().strip("\"'`").strip()
        t = re.sub(r"\s+", " ", t)
        if t.endswith(".") and not t[-2:-1].isdigit():
            t = t[:-1].strip()
        if not t or len(t) > 70 or len(t.split()) > 8:
            continue
        low = t.lower()
        if low in seen:
            continue
        seen.add(low)
        out.append(t)
        if len(out) >= max_terms:
            break
    return out


def drop_question_echo(terms: list[str], question: str) -> list[str]:
    """去掉"所有 token 都已经出现在问题里"的词——对 BM25 零增益，只增加噪声预算。"""
    q_tok = set(tokenize_split(question))
    kept = [t for t in terms if set(tokenize_split(t)) - q_tok]
    return kept if len(kept) >= 3 else terms


def build_expanded(terms: list[str], question: str) -> str:
    """补词在前、原句在后。原句必须逐字保留（含首尾空白），否则不是"原句原样"。"""
    return ((" ".join(terms) + " ") if terms else "") + question


# --------------------------------------------------------------------------- #
# 调用
# --------------------------------------------------------------------------- #
def chat_once(question: str, key: str, retries: int = 5) -> dict:
    body = {
        "model": MODEL,
        "temperature": 0,
        "max_tokens": 260,
        "enable_thinking": False,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": USER_TEMPLATE.format(q=question)},
        ],
    }
    req = urllib.request.Request(
        CHAT_URL,
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    last = None
    for attempt in range(retries):
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                data = json.loads(r.read())
            msg = data["choices"][0]["message"]
            content = (msg.get("content") or "").strip()
            if not content:
                raise RuntimeError("empty content: " + json.dumps(data)[:200])
            return {"content": content, "usage": data.get("usage", {}), "elapsed": round(time.time() - t0, 2)}
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read()[:200]!r}"
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(min(30, 2 ** attempt))
                continue
            raise RuntimeError(last)
        except Exception as e:  # 超时/连接重置
            last = repr(e)
            if attempt < retries - 1:
                time.sleep(min(30, 2 ** attempt))
                continue
            raise RuntimeError(last)
    raise RuntimeError(str(last))


def work(idx: int, q: dict, key: str) -> dict:
    qid = f"expertwritten-{idx:04d}"
    r = chat_once(q["question"], key)
    terms = drop_question_echo(parse_terms(r["content"]), q["question"])
    return {
        "qid": qid,
        "question": q["question"],
        "terms": terms,
        "expanded": build_expanded(terms, q["question"]),
        "raw": r["content"],
        "model": MODEL,
        "usage": r["usage"],
        "_elapsed": r["elapsed"],
    }


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def run(limit: int = 200) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    qs = read_jsonl(RAW / "wixqa_expertwritten.jsonl")[:limit]
    done = {r["qid"] for r in read_jsonl(TERMS_FILE) if r.get("terms")}
    todo = [(i, q) for i, q in enumerate(qs) if f"expertwritten-{i:04d}" not in done]
    print(f"题 {len(qs)} | 已有 {len(done)} | 待跑 {len(todo)}", flush=True)
    if not todo:
        finalize()
        return

    key = load_key()
    t0 = time.time()
    stats: list[dict] = []
    fails: list[dict] = []
    n = 0
    with TERMS_FILE.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=N_WORKERS) as ex:
        futs = {ex.submit(work, i, q, key): (i, q) for i, q in todo}
        for fu in as_completed(futs):
            i, q = futs[fu]
            qid = f"expertwritten-{i:04d}"
            try:
                row = fu.result()
            except Exception as e:
                fails.append({"qid": qid, "error": str(e)[:300]})
                print(f"  FAIL {qid}: {str(e)[:120]}", flush=True)
                continue
            elapsed = row.pop("_elapsed")
            stats.append({"qid": qid, "elapsed": elapsed, "usage": row["usage"], "n_terms": len(row["terms"])})
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
            n += 1
            if n % 20 == 0:
                print(f"  {n}/{len(todo)} {time.time()-t0:.0f}s", flush=True)

    finalize()
    total_elapsed = time.time() - t0
    rows = read_jsonl(TERMS_FILE)
    usage_keys = ("prompt_tokens", "completion_tokens", "total_tokens")
    prev = json.loads(STATS_FILE.read_text(encoding="utf-8")) if STATS_FILE.exists() else {"per_q": []}
    per_q = [x for x in prev.get("per_q", []) if x["qid"] not in {s["qid"] for s in stats}] + stats
    sums = {k: sum(x["usage"].get(k, 0) or 0 for x in per_q) for k in usage_keys}
    summary = {
        "model": MODEL,
        "temperature": 0,
        "workers": N_WORKERS,
        "n_questions": len(qs),
        "n_ok": len(rows),
        "n_failed_this_run": len(fails),
        "fails": fails,
        "this_run_seconds": round(total_elapsed, 1),
        "this_run_calls": len(stats),
        "sum_elapsed_all_calls": round(sum(x["elapsed"] for x in per_q), 1),
        "usage_total": sums,
        "per_q": sorted(per_q, key=lambda x: x["qid"]),
    }
    STATS_FILE.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"完成 {n} 条 | 文件共 {len(rows)} 条 | 本次 {total_elapsed:.0f}s | token {sums['total_tokens']}")
    if len(rows) < len(qs):
        missing = [f"expertwritten-{i:04d}" for i in range(len(qs)) if f"expertwritten-{i:04d}" not in {r['qid'] for r in rows}]
        print(f"仍缺 {len(missing)} 条：{missing[:10]}")
        raise SystemExit(1)


def finalize() -> None:
    """按 qid 排序、去重，重写 terms.jsonl（保证 200 行整齐）。"""
    rows = read_jsonl(TERMS_FILE)
    if not rows:
        return
    best = {}
    for r in rows:
        if r.get("terms"):
            r["expanded"] = build_expanded(r["terms"], r["question"])
            best[r["qid"]] = r
        else:
            best.setdefault(r["qid"], r)
    ordered = [best[k] for k in sorted(best)]
    tmp = TERMS_FILE.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        for r in ordered:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    tmp.replace(TERMS_FILE)


# --------------------------------------------------------------------------- #
# 自检
# --------------------------------------------------------------------------- #
def check() -> None:
    idx = ArticleBM25.load(ROOT / "data" / "cache" / "bm25_article_split")
    vocab = set(idx.post)
    rows = read_jsonl(TERMS_FILE)
    kb = {str(r["id"]): r for r in read_jsonl(RAW / "wix_kb_corpus.jsonl")}

    total_terms = 0
    oov_terms = 0
    oov_tokens = 0
    total_tokens = 0
    oov_examples = []
    counts = []
    per_q = []
    for r in rows:
        counts.append(len(r["terms"]))
        bad = []
        for t in r["terms"]:
            toks = tokenize_split(t)
            total_terms += 1
            total_tokens += len(toks)
            miss = [x for x in toks if x not in vocab]
            oov_tokens += len(miss)
            if miss:
                oov_terms += 1
                bad.append({"term": t, "oov": miss})
                if len(oov_examples) < 40:
                    oov_examples.append({"qid": r["qid"], "term": t, "oov": miss})
        per_q.append({"qid": r["qid"], "n_terms": len(r["terms"]), "n_tokens": sum(len(tokenize_split(t)) for t in r["terms"]), "oov": bad})

    counts_sorted = sorted(counts)
    def pct(p):
        return counts_sorted[min(len(counts_sorted) - 1, int(p * len(counts_sorted)))]

    out = {
        "n_rows": len(rows),
        "n_terms_total": total_terms,
        "n_token_total": total_tokens,
        "oov_term_count": oov_terms,
        "oov_term_rate": round(oov_terms / max(1, total_terms), 4),
        "oov_token_count": oov_tokens,
        "oov_token_rate": round(oov_tokens / max(1, total_tokens), 4),
        "terms_per_q": {"min": min(counts), "p25": pct(0.25), "median": pct(0.5), "p75": pct(0.75), "max": max(counts),
                        "mean": round(sum(counts) / len(counts), 2)},
        "tokens_added_per_q": {"min": min(x["n_tokens"] for x in per_q),
                               "median": sorted(x["n_tokens"] for x in per_q)[len(per_q) // 2],
                               "max": max(x["n_tokens"] for x in per_q),
                               "mean": round(sum(x["n_tokens"] for x in per_q) / len(per_q), 2)},
        "oov_examples": oov_examples,
        "per_q": per_q,
    }
    CHECK_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    # 抽样 5 题的完整上下文，供人工判断
    picks = [0, 5, 42, 123, 188]
    lines = ["# 抽样 5 题（自检用）\n"]
    for i in picks:
        qid = f"expertwritten-{i:04d}"
        r = next((x for x in rows if x["qid"] == qid), None)
        if not r:
            continue
        q = [x for x in read_jsonl(RAW / "wixqa_expertwritten.jsonl")][i]
        lines.append(f"\n## {qid}（金标 {len(q['article_ids'])} 篇）")
        lines.append(f"- Q: {q['question']}")
        lines.append(f"- terms: {', '.join(r['terms'])}")
        lines.append(f"- expanded: {r['expanded']}")
        for a in q["article_ids"]:
            art = kb.get(a, {})
            lines.append(f"- gold title: {art.get('title', '')}")
            lines.append(f"  gold head: {(art.get('contents') or '')[:220].replace(chr(10), ' ')}")
    (OUT / "selfcheck_sample.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({k: v for k, v in out.items() if k not in ("per_q", "oov_examples")}, ensure_ascii=False, indent=2))
    print(f"→ {CHECK_FILE}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        check()
    else:
        run(args.limit)
        check()


if __name__ == "__main__":
    main()
