"""Audit the actual v4.7 and candidate inputs; no models or retrieval calls."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = Path(__file__).resolve().parent
BASE = ROOT / "data/cache/ctx_v4_7_compact_struct_p60v2.jsonl"
CANDIDATE = RUN / "candidate.jsonl"
KB_PATH = ROOT / "data/raw/wix_kb_corpus.jsonl"
DOCTYPE_PATH = ROOT / "data/cache/doctype_deepseek.jsonl"
PROBE = ROOT / "runs/index/probe60_v2.jsonl"
REPORT = RUN / "offline_compare.md"
BODY_BUDGET, EFFECTIVE_BUDGET = 20_000, 22_000
SEP = "\n\n"


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def body(text: str, index: int) -> tuple[str, str]:
    overview = ""
    if index == 0 and "===========================\n" in text:
        overview, text = text.split("===========================\n", 1)
        overview += "===========================\n"
    match = re.match(rf"^\[Doc {index + 1}\] ([^\n]*)\n", text)
    assert match, f"missing Doc {index + 1} header"
    end = f"\n[/Doc {index + 1}]"
    assert text.endswith(end), f"missing Doc {index + 1} end"
    return overview, text[match.end():-len(end)]


def kb_bodies() -> dict[str, str]:
    result = {}
    for row in read(KB_PATH):
        title = (row.get("title") or "").strip()
        text = (row.get("contents") or "").strip()
        if title and text.startswith(title):
            text = text[len(title):].lstrip("\n")
        result[str(row["id"])] = text.strip()
    return result


def doctypes() -> dict[str, str]:
    return {str(x["article_id"]): str(x.get("label") or "").strip()
            for x in read(DOCTYPE_PATH)}


def sentence_units(text: str) -> set[str]:
    out = set()
    for paragraph in re.split(r"\n\s*\n", text):
        parts = re.split(r"(?<=[.!?])(?:[\u00a0\t ]*\n+|[\u00a0\t ]+|(?=[A-Z“]))", paragraph.strip())
        out.update(x.strip() for x in parts if x.strip())
    return out


def main() -> None:
    base, cand = read(BASE), read(CANDIDATE)
    qids = [x["qid"] for x in read(PROBE)]
    assert [x["qid"] for x in base] == qids == [x["qid"] for x in cand]
    kb, dtype = kb_bodies(), doctypes()
    changed, errors, body_sizes, effective_sizes = [], [], [], []
    focus = {}
    statuses = ["Expires in", "Expired:", "Final:", "Accepted:", "Disputed:", "Lost:", "Won:"]
    for old, new in zip(base, cand):
        old_ids = [x["article_id"] for x in old["items"]]
        new_ids = [x["article_id"] for x in new["items"]]
        if old_ids != new_ids:
            errors.append(f"{old['qid']}: article order changed")
        if old.get("contexts") != [x["text"] for x in old["items"]]:
            errors.append(f"{old['qid']}: baseline contexts differ from item texts")
        if new.get("contexts") != [x["text"] for x in new["items"]]:
            errors.append(f"{old['qid']}: candidate contexts differ from item texts")
        old_bodies, new_bodies, additions = [], [], []
        old_overview = new_overview = None
        for i, (a, b) in enumerate(zip(old["items"], new["items"])):
            oa, ob = body(a["text"], i)
            na, nb = body(b["text"], i)
            old_overview = oa if i == 0 else old_overview
            new_overview = na if i == 0 else new_overview
            if oa != na:
                errors.append(f"{old['qid']}: overview changed")
            if not nb.startswith(ob):
                errors.append(f"{old['qid']} Doc{i+1}: original body not preserved verbatim")
                suffix = ""
            else:
                suffix = nb[len(ob):]
            old_bodies.append(ob)
            new_bodies.append(nb)
            if suffix:
                if not suffix.startswith(SEP):
                    errors.append(f"{old['qid']} Doc{i+1}: malformed append boundary")
                chunks = [x for x in suffix[len(SEP):].split(SEP) if x]
                units = sentence_units(kb[a["article_id"]])
                for chunk in chunks:
                    if chunk not in units:
                        errors.append(f"{old['qid']} Doc{i+1}: added text is not a complete KB sentence/segment")
                additions.append((i + 1, len(chunks), chunks))
        old_total = sum(len(x["text"]) for x in old["items"]) + len(old["items"]) - 1
        new_total = sum(len(x["text"]) for x in new["items"]) + len(new["items"]) - 1
        body_total = sum(map(len, new_bodies))
        body_sizes.append(body_total)
        effective_sizes.append(new_total)
        if body_total > BODY_BUDGET or new_total > EFFECTIVE_BUDGET:
            errors.append(f"{old['qid']}: budget exceeded ({body_total}/{new_total})")
        if additions:
            changed.append((old["qid"], body_total, old_total, new_total, additions))
        if old["qid"] in {"expertwritten-0031", "expertwritten-0023", "expertwritten-0180"}:
            all_text = "\n".join(x["text"] for x in new["items"])
            doc1 = new_bodies[0]
            focus[old["qid"]] = {
                "status_doc1": sum(x.casefold() in doc1.casefold() for x in statuses),
                "status_all_context": sum(x.casefold() in all_text.casefold() for x in statuses),
                "customer_care": "Customer Care" in new_bodies[0],
                "permission_sentence": "You can only apply filters and sorts to datasets that are set to the Read or Read & Write mode." in new_bodies[0],
                "base_body_chars": sum(map(len, old_bodies)),
                "candidate_body_chars": body_total,
                "doc1_body_chars": len(doc1),
                "effective_chars": new_total,
                "doc1_type": dtype.get(new["items"][0]["article_id"], ""),
                "first_status_offset_in_kb": kb[new["items"][0]["article_id"]].casefold().find("expires in"),
            }

    lines = [
        "# v4.7 vs seed-preserving candidate: actual context audit", "",
        "Read-only offline comparison of `data/cache/ctx_v4_7_compact_struct_p60v2.jsonl` and this run's `candidate.jsonl`.",
        "No model, retrieval, re-ranking, or gold-guided in-article selection was used.", "",
        f"- Questions: {len(base)}; exact qid/order match with `probe60_v2`: **{len(base) == 60}**.",
        f"- Retrieved article IDs and order: unchanged on all questions: **{not any('article order changed' in e for e in errors)}**.",
        f"- Overview strings: unchanged: **{not any('overview changed' in e for e in errors)}**; inherited from v4.7 (`OVERVIEW_PENALTY=0.03`).",
        f"- Original body text retained verbatim as each candidate body's prefix: **{not any('original body not preserved' in e for e in errors)}**.",
        f"- Every added segment matches a complete source sentence/segment in the same KB article: **{not any('complete KB' in e for e in errors)}**.",
        f"- Added body segments: {sum(n for *_, docs in changed for _, n, _ in docs)} across {sum(len(docs) for *_, docs in changed)} document bodies / {len(changed)} questions.",
        f"- Body budget: maximum **{max(body_sizes):,} / 20,000**; over-budget questions **{sum(x > BODY_BUDGET for x in body_sizes)}**.",
        f"- Total context budget: maximum **{max(effective_sizes):,} / 22,000**; over-budget questions **{sum(x > EFFECTIVE_BUDGET for x in effective_sizes)}**.",
        "", "## Three requested evidence checks", "",
        "| qid | Refusal status labels in Doc 1 (7) / all contexts | Customer Care in Doc 1 | Full Read/Read & Write sentence | Assessment |",
        "|---|---:|---|---|---|",
    ]
    f31 = focus["expertwritten-0031"]
    f23 = focus["expertwritten-0023"]
    f180 = focus["expertwritten-0180"]
    lines.append(f"| 0031 | {f31['status_doc1']}/7; {f31['status_all_context']}/7 | — | — | {'PASS' if f31['status_doc1']==7 else 'FAIL'} |")
    lines.append(f"| 0023 | — | {'保留' if f23['customer_care'] else '缺失'} | — | {'PASS' if f23['customer_care'] else 'FAIL'} |")
    lines.append(f"| 0180 | — | — | {'保留' if f180['permission_sentence'] else '缺失'} | {'PASS' if f180['permission_sentence'] else 'FAIL'} |")
    lines += ["", "0031 status labels checked: `Expires in`, `Expired`, `Final`, `Accepted`, `Disputed`, `Lost`, `Won`.",
              f"The 0031 Doc 1 article is type `{f31['doc1_type']}`; `Expires in` first occurs at KB body offset {f31['first_status_offset_in_kb']:,}.",
              f"0031 Doc 1 seed is 3,408 chars; its candidate is {f31['doc1_body_chars']:,} chars. The v4.7 overview soft cap is 3,800 chars per overview article. The whole question's body grows {f31['base_body_chars']:,}→{f31['candidate_body_chars']:,}, leaving {BODY_BUDGET-f31['candidate_body_chars']:,} aggregate body chars, but the fixed per-overview cap blocks contiguous expansion from the seed to the status section.",
              "", "## Changed questions and appended segments", ""]
    if not changed:
        lines.append("No body additions were made.")
    for qid, base_body, old_total, new_total, docs in changed:
        lines.append(f"### {qid} — body {base_body:,} chars; total context {old_total:,} → {new_total:,}")
        for rank, count, chunks in docs:
            lines.append(f"- Doc {rank}: appended {count} complete segment(s):")
            for chunk in chunks:
                lines.append(f"  - `{chunk.replace('`', '\\`')}`")
    lines += ["", "## Deletion, splice, and budget scan", "",
              f"- Body deletions: **{sum('original body not preserved' in e for e in errors)}**; the test is exact prefix retention for every selected document.",
              f"- Incomplete or non-KB appended segments: **{sum('complete KB' in e for e in errors)}**.",
              f"- Article order/overview/budget failures: **{len(errors)} total errors**."]
    if errors:
        lines += ["", "### Findings", ""] + [f"- {e}" for e in errors]
    lines.append("")
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:25]))
    print(f"report={REPORT}")
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
