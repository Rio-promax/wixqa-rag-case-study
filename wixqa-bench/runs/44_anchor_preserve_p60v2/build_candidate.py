"""Build an offline p60v2 candidate from the frozen v4.7 contexts.

The v4.7 body is an immutable seed. This builder only appends complete KB
sentences found around that seed's hit anchors, within the existing per-doc
and per-question budgets. It performs no retrieval or model calls.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = Path(__file__).resolve().parent
BASE = ROOT / "data/cache/ctx_v4_7_compact_struct_p60v2.jsonl"
KB_PATH = ROOT / "data/raw/wix_kb_corpus.jsonl"
DOCTYPE_PATH = ROOT / "data/cache/doctype_deepseek.jsonl"
OUT = RUN / "candidate.jsonl"
AUDIT = RUN / "build_audit.json"

BODY_BUDGET = 20_000
MAX_EFFECTIVE = 22_000
SINGLE_CAP = 8_000
OVERVIEW_CAP = 3_800
SHORT_ARTICLE_MAX = 2_500
MIN_GAIN = 200
SEP = "\n\n"
RESTRICTED = {"marketing"}
ALLOWED = {"howto", "troubleshoot", "policy", "reference", "overview"}
DOC_HEAD = re.compile(r"^\[Doc (\d+)\] ([^\n]*)\n")
SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])(?:[\u00a0\t ]*\n+|[\u00a0\t ]+|(?=[A-Z“]))")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def load_kb() -> dict[str, dict[str, str]]:
    result = {}
    for row in read_jsonl(KB_PATH):
        aid = str(row["id"])
        title = (row.get("title") or "").strip()
        body = (row.get("contents") or "").strip()
        if title and body.startswith(title):
            body = body[len(title):].lstrip("\n")
        result[aid] = {"title": title, "body": body.strip()}
    return result


def load_doctypes() -> dict[str, str]:
    return {str(x["article_id"]): str(x.get("label") or "").strip()
            for x in read_jsonl(DOCTYPE_PATH)}


def parse_item(text: str, index: int) -> tuple[str, str, str]:
    """Return overview prefix, document title, and original body verbatim."""
    overview = ""
    if index == 0 and "===========================\n" in text:
        overview, text = text.split("===========================\n", 1)
        overview += "===========================\n"
    m = DOC_HEAD.match(text)
    assert m and int(m.group(1)) == index + 1, f"Doc {index + 1}: malformed header"
    title = m.group(2)
    close = f"\n[/Doc {index + 1}]"
    assert text.endswith(close), f"Doc {index + 1}: malformed closing boundary"
    return overview, title, text[m.end():-len(close)]


def compact_map(text: str) -> tuple[str, list[int], list[int]]:
    chars, starts, ends = [], [], []
    for i, ch in enumerate(text):
        if not ch.isspace():
            chars.append(ch)
            starts.append(i)
            ends.append(i + 1)
    return "".join(chars), starts, ends


def anchor_spans(kb_body: str, seed: str) -> list[tuple[int, int]]:
    """Locate complete seed sentences (or long sentence fragments) in KB."""
    source, starts, ends = compact_map(kb_body)
    spans = []
    for line in seed.splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if len(re.sub(r"\s+", "", line)) < 20 or line.startswith("[") or line.startswith("(前提:"):
            continue
        for sentence in re.split(r"(?<=[.!?:])\s+", line):
            probe = re.sub(r"\s+", "", sentence)
            if len(probe) < 20:
                continue
            probes = [probe] if len(probe) < 40 else [probe, probe[:40], probe[-40:]]
            found = False
            for needle in probes:
                pos = source.find(needle)
                while pos >= 0:
                    spans.append((starts[pos], ends[pos + len(needle) - 1]))
                    found = True
                    pos = source.find(needle, pos + len(needle))
                if found:
                    break
    return spans


def sentence_units(text: str) -> list[tuple[int, int, str]]:
    """Split source into full sentence units, preserving unsplit paragraphs."""
    units = []
    for pm in re.finditer(r"[^\n](?:.*?)(?=\n\s*\n|$)", text, re.S):
        block = pm.group().strip()
        if not block:
            continue
        # UI step lines stay intact; long prose paragraphs split at sentence ends.
        cursor = pm.start() + len(pm.group()) - len(pm.group().lstrip())
        pieces = SENTENCE_BOUNDARY.split(block)
        if len(pieces) == 1:
            units.append((cursor, cursor + len(block), block))
            continue
        for piece in pieces:
            piece = piece.strip()
            if not piece:
                continue
            pos = text.find(piece, cursor, pm.end())
            if pos < 0:
                pos = cursor
            units.append((pos, pos + len(piece), piece))
            cursor = pos + len(piece)
    return units


def expand_seed(kb_body: str, seed: str, limit: int) -> tuple[str, int, int]:
    """Keep seed byte-for-byte and append complete, nearby source sentences."""
    if limit <= len(seed):
        return seed, 0, 0
    anchors = anchor_spans(kb_body, seed)
    if not anchors:
        return seed, 0, 0
    units = sentence_units(kb_body)
    candidates = []
    for start, end, sentence in units:
        if not any(start < ae and end > ass for ass, ae in anchors):
            continue
        candidates.append((start, end, sentence))
    # Expand outwards from the nearest edge of any hit sentence.
    if not candidates:
        return seed, 0, 0
    occupied = {(s, e) for s, e, _ in candidates}
    rest = [u for u in units if (u[0], u[1]) not in occupied]
    rest.sort(key=lambda u: (
        min(min(abs(u[0] - ae), abs(u[1] - ass)) for ass, ae in anchors), u[0]
    ))
    additions = []
    used = len(seed)
    seed_norm = re.sub(r"\s+", "", seed).casefold()
    for start, end, sentence in rest:
        normalized = re.sub(r"\s+", "", sentence).casefold()
        if len(normalized) < 20 or normalized in seed_norm:
            continue
        cost = len(sentence) + len(SEP)
        if used + cost <= limit:
            additions.append((start, sentence))
            used += cost
    additions.sort()
    # Do not alter or truncate the original hit text; additions are full source units.
    return seed + (SEP + SEP.join(x[1] for x in additions) if additions else ""), len(additions), len(anchors)


def render(overview: str, index: int, title: str, body: str) -> str:
    prefix = overview if index == 0 else ""
    return f"{prefix}[Doc {index + 1}] {title}\n{body}\n[/Doc {index + 1}]"


def main() -> None:
    kb, doctypes = load_kb(), load_doctypes()
    rows = read_jsonl(BASE)
    out, totals = [], {"base_body_chars": 0, "candidate_body_chars": 0,
                       "expansion_sentences": 0, "anchor_ranges": 0,
                       "max_body": 0, "max_effective": 0,
                       "questions_over_body": 0, "questions_over_effective": 0,
                       "seed_not_preserved": [], "article_order_changed": []}
    for row in rows:
        items = copy.deepcopy(row["items"])
        original_ids = [x["article_id"] for x in items]
        parsed = [parse_item(x["text"], i) for i, x in enumerate(items)]
        overview = parsed[0][0]
        seeds = [x[2] for x in parsed]
        dtypes = [doctypes.get(x["article_id"], "") for x in items]
        bodies = list(seeds)
        candidates = []
        for i, item in enumerate(items):
            dt = dtypes[i]
            if dt in RESTRICTED or dt not in ALLOWED:
                continue
            rec = kb.get(item["article_id"])
            if not rec or not rec["body"]:
                continue
            cap = OVERVIEW_CAP if dt == "overview" else SINGLE_CAP
            limit = min(cap, len(rec["body"]))
            if limit <= len(seeds[i]) + MIN_GAIN:
                continue
            if i < 3 or (i >= 3 and len(rec["body"]) <= SHORT_ARTICLE_MAX):
                candidates.append((i, limit))
        head = [(i, cap) for i, cap in candidates if i < 3]
        tail = [(i, cap) for i, cap in candidates if i >= 3]
        # Spend remaining quota in fixed rank order, never trimming any seed.
        # This lets an early hit window reach its adjacent evidence before later
        # documents consume the per-question budget.
        for i, cap in sorted(candidates):
            allowance = min(cap, BODY_BUDGET - sum(len(b) for j, b in enumerate(bodies) if j != i))
            if allowance > len(seeds[i]) + MIN_GAIN:
                bodies[i], n, a = expand_seed(kb[items[i]["article_id"]]["body"], seeds[i], allowance)
                totals["expansion_sentences"] += n
                totals["anchor_ranges"] += a
        texts = [render(overview, i, parsed[i][1], bodies[i]) for i in range(len(items))]
        for item, text, seed in zip(items, texts, seeds):
            if seed not in text:
                totals["seed_not_preserved"].append(row["qid"])
            item["text"] = text
        if [x["article_id"] for x in items] != original_ids:
            totals["article_order_changed"].append(row["qid"])
        body_chars = sum(map(len, bodies))
        effective = sum(map(len, texts)) + max(0, len(texts) - 1)
        totals["base_body_chars"] += sum(map(len, seeds))
        totals["candidate_body_chars"] += body_chars
        totals["max_body"] = max(totals["max_body"], body_chars)
        totals["max_effective"] = max(totals["max_effective"], effective)
        totals["questions_over_body"] += body_chars > BODY_BUDGET
        totals["questions_over_effective"] += effective > MAX_EFFECTIVE
        result = copy.deepcopy(row)
        result["items"] = items
        result["contexts"] = texts
        result["diag"] = {**row.get("diag", {}), "ctx_variant": "v47_seed_preserved_anchor_expand"}
        out.append(result)
    with OUT.open("w", encoding="utf-8") as fh:
        for row in out:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    totals["n"] = len(out)
    totals["avg_base_body_chars"] = totals["base_body_chars"] / max(len(out), 1)
    totals["avg_candidate_body_chars"] = totals["candidate_body_chars"] / max(len(out), 1)
    AUDIT.write_text(json.dumps(totals, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(totals, ensure_ascii=False, indent=2))
    print(f"candidate={OUT}")


if __name__ == "__main__":
    main()
