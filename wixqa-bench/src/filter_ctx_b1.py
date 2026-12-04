"""Route B1 第一步：用轻量 LLM（默认 qwen3.8-flash）从候选 Top-10 中剔除明显无关干扰文（高召回剔噪）。

用法（相对 wixqa-bench/）：
  python src/filter_ctx_b1.py \
    --ctx-file data/cache/ctx_v4_4_p60.jsonl \
    --qids-file runs/34_badcase10_deepv2_b1/badcase10_qids.txt \
    --out runs/34_badcase10_deepv2_b1/ctx_b1_qwen38_10q.jsonl
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import config as C  # noqa: E402
import corpus  # noqa: E402

SYSTEM_PROMPT = """You are a high-recall noise-rejection filter for a Wix customer support RAG pipeline.
Given a customer question and N retrieved candidate documents (each shown with its title and excerpt), identify ONLY the documents that are CLEARLY IRRELEVANT noise and should be dropped.

Rules:
1. Scan ALL candidate documents from 1 to N carefully (later documents such as 6–10 may still contain the true answer).
2. Put an index into "drop" ONLY when that document is clearly about an unrelated Wix product, a different editor, or a completely unrelated topic that CANNOT help answer any sub-question, branch, platform (e.g., desktop vs. Wix app), or plausible cause (e.g., CMS/dynamic page issues, Store Orders vs. Billing History, Sitemap/SEO).
3. KEEP every document that is directly relevant, partially relevant, or could plausibly explain an alternative branch, edge case, or troubleshooting step. When in doubt, DO NOT drop it.
4. Never drop all documents.

Reply with JSON only:
{"drop": [<1-based integer indices of clearly irrelevant docs>], "reason": "<one brief sentence>"}"""


def load_qids(path: Path) -> list[str]:
    out: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("{"):
            out.append(json.loads(s)["qid"])
        else:
            out.append(s)
    return out


def load_qa_map(subset: str = "expertwritten") -> dict[str, dict]:
    return {r["qid"]: r for r in corpus.load_qa(subset)}


def summarize_doc(idx: int, text: str, preview_chars: int) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    title = lines[0] if lines else f"[Doc {idx}]"
    body = "\n".join(lines[1:])[:preview_chars].strip()
    return f"=== Candidate {idx} ===\nTitle: {title}\nExcerpt: {body}"


def parse_drop(raw_text: str, n_docs: int) -> tuple[list[int], list[int], str, bool]:
    """解析 JSON 返回的 1-based 剔除索引，返回 (keep_1based, drop_1based, reason, used_fallback)。"""
    cleaned = raw_text.strip()
    m = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if m:
        cleaned = m.group(0)
    try:
        obj = json.loads(cleaned)
        raw_drop = obj.get("drop", [])
        reason = str(obj.get("reason", ""))
        drop_set: set[int] = set()
        drop_list: list[int] = []
        for x in raw_drop:
            try:
                i = int(x)
            except (TypeError, ValueError):
                continue
            if 1 <= i <= n_docs and i not in drop_set:
                drop_set.add(i)
                drop_list.append(i)
        keep = [i for i in range(1, n_docs + 1) if i not in drop_set]
        if keep:
            return keep, sorted(drop_list), reason, False
    except Exception:  # noqa: BLE001
        pass
    fallback = list(range(1, n_docs + 1))
    return fallback, [], f"FALLBACK_KEEP_ALL (raw={raw_text[:120]!r})", True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ctx-file", default="data/cache/ctx_v4_4_p60.jsonl")
    ap.add_argument("--qids-file", required=True)
    ap.add_argument("--subset", default="expertwritten")
    ap.add_argument("--model", default="qwen3.8-flash")
    ap.add_argument("--preview-chars", type=int, default=900)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    ctx_path = ROOT / args.ctx_file if not Path(args.ctx_file).is_absolute() else Path(args.ctx_file)
    qids_path = ROOT / args.qids_file if not Path(args.qids_file).is_absolute() else Path(args.qids_file)
    out_path = ROOT / args.out if not Path(args.out).is_absolute() else Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    target_qids = load_qids(qids_path)
    qa_map = load_qa_map(args.subset)
    ctx_map = {
        r["qid"]: r
        for line in ctx_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
        for r in [json.loads(line)]
    }

    client = C.make_client()
    extra_body = {"enable_thinking": False} if "qwen3" in args.model.lower() else None

    out_rows: list[dict] = []
    for pos, qid in enumerate(target_qids, 1):
        rec = ctx_map[qid]
        qa = qa_map[qid]
        question = qa["question"]
        gold_ids = set(qa.get("article_ids") or [])
        items = rec.get("items") or [{"article_id": "", "text": t} for t in rec["contexts"]]
        n_docs = len(items)
        candidates_block = "\n\n".join(
            summarize_doc(i + 1, it["text"], args.preview_chars) for i, it in enumerate(items)
        )
        user_msg = (
            f"Customer Question:\n{question}\n\n"
            f"Candidate Documents ({n_docs} total):\n{candidates_block}"
        )
        kwargs: dict = {
            "model": args.model,
            "temperature": 0.0,
            "max_tokens": 250,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_msg},
            ],
        }
        if extra_body is not None:
            kwargs["extra_body"] = extra_body

        resp = client.chat.completions.create(**kwargs)
        raw_content = resp.choices[0].message.content or ""
        keep_1based, drop_1based, reason, used_fallback = parse_drop(raw_content, n_docs)

        kept_items = [items[i - 1] for i in keep_1based]
        kept_contexts = [it["text"] for it in kept_items]
        before_chars = sum(len(it["text"]) for it in items)
        after_chars = sum(len(it["text"]) for it in kept_items)
        usage = getattr(resp, "usage", None)
        toks = {
            "prompt_tokens": getattr(usage, "prompt_tokens", 0) if usage else 0,
            "completion_tokens": getattr(usage, "completion_tokens", 0) if usage else 0,
        }

        before_hit = gold_ids <= {it.get("article_id") for it in items} if gold_ids else False
        after_hit = gold_ids <= {it.get("article_id") for it in kept_items} if gold_ids else False

        new_rec = {
            **rec,
            "items": kept_items,
            "contexts": kept_contexts,
            "filter_meta": {
                "model": args.model,
                "mode": "drop_only",
                "before_docs": n_docs,
                "after_docs": len(kept_items),
                "before_chars": before_chars,
                "after_chars": after_chars,
                "keep_1based": keep_1based,
                "drop_1based": drop_1based,
                "before_all_hit": before_hit,
                "after_all_hit": after_hit,
                "used_fallback": used_fallback,
                "reason": reason,
                "usage": toks,
            },
        }
        out_rows.append(new_rec)
        print(
            f"[{pos}/{len(target_qids)}] {qid}: {n_docs}->{len(kept_items)} docs "
            f"({before_chars}->{after_chars} chars) hit:{int(before_hit)}->{int(after_hit)} "
            f"drop={drop_1based} keep={keep_1based} | {reason[:65]}"
        )

    out_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in out_rows) + "\n",
        encoding="utf-8",
    )
    print(f"-> {out_path} ({len(out_rows)} rows)")


if __name__ == "__main__":
    main()
