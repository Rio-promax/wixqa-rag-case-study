"""术语表构建：分步执行，每步产物落 data/glossary/。

步骤：
    python src/build_glossary.py --step candidates   # 1 多源抽候选
    python src/build_glossary.py --step clean        # 2 剥噪声、归并变体
    python src/build_glossary.py --step classify     # 3 分类 + 产品线归属
    python src/build_glossary.py --step review       # 4 抽检表 + 待人工确认清单
    python src/build_glossary.py --step export       # 5 导出终版 + 统计

设计依据（检索到的实践）：
- Elastic synonym 文档：等价组用逗号，expand=false 时首词为规范形式 → canonical 取首词
- concept-extractor：命名源按可信度排序，产出候选交人审，不下结论
- ubiquitous-language：一个概念一个规范名，其余列入 aliases
- Azure / 中文实战：过宽规则会顶起无关文档，必须限制 DF 上限

硬规则见 RULES 常量。
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import exp_paper3 as P  # noqa: E402

RAW = ROOT / "data" / "raw"
GL = ROOT / "data" / "glossary"
GL.mkdir(parents=True, exist_ok=True)

CAND = GL / "candidates.jsonl"
CLEAN = GL / "clean.jsonl"
TYPED = GL / "typed.jsonl"
FINAL = GL / "glossary.jsonl"

# ---------------- 规则 ----------------
MAX_DF_RATE = 0.05  # 出现在超过 5% 文章里的，是泛词
MIN_DF = 2

NOISE_HEADS = (
    "click", "tap", "select", "choose", "enter", "go to", "open", "press", "type",
    "drag", "hover", "scroll", "right-click", "double-click", "check", "uncheck",
    "if you", "you can", "make sure", "note that", "for example", "learn more",
    "read more", "find out", "sign in", "log in", "set up your", "add your",
)
NOISE_TAILS = ("request", "requests")  # 功能申请模板后缀，不是产品
STOPWORDS = set(
    "the a an and or of to for in on with your you my this that these those it is are be "
    "from by at as we i our all any each other more most some such no not only own same "
    "than too very can will just should now here there when where which who how what".split()
)

COLON = re.compile(r"^([^:]{3,45}):\s")
TITLE_CASE = re.compile(r"\b([A-Z][a-zA-Z]{2,}(?:\s+[A-Z][a-zA-Z]{2,}){1,3})\b")
QUOTED = re.compile(r"[\"“”]([A-Z][^\"“”\n]{2,50})[\"“”]")
UI_PATH = re.compile(r"\b([A-Z][A-Za-z ]{2,30}(?:\s*>\s*[A-Za-z][A-Za-z ]{1,30}){1,4})")
VERSION = re.compile(r"\b(?:version\s+)?(\d+\.\d+(?:\.\d+)?)\b")
WIX_ANY = re.compile(r"\b(Wix\s+[A-Z][A-Za-z]*(?:\s+[A-Z][A-Za-z]*)?)")


def norm(s: str) -> str:
    s = s.strip().strip(".,;:!?()[]{}'\"“”")
    s = re.sub(r"\s+", " ", s)
    return s


def is_noise(s: str) -> bool:
    low = s.lower()
    if low.startswith(NOISE_HEADS):
        return True
    if low.endswith(NOISE_TAILS):
        return True
    toks = low.split()
    if not toks:
        return True
    if all(t in STOPWORDS for t in toks):
        return True
    if len(toks) == 1 and (len(toks[0]) < 3 or toks[0] in STOPWORDS):
        return True
    if not re.search(r"[A-Za-z]", s):
        return True
    # 全大写缩写要保留（API/CMS/SEO），全小写单字丢弃
    if s.islower() and len(toks) == 1:
        return True
    return False


def load_docs() -> list[dict]:
    rows = []
    for i, r in enumerate(P.read_jsonl(RAW / "wix_kb_corpus.jsonl")):
        rows.append(
            {
                "id": str(r["id"]),
                "title": (r.get("title") or "").strip(),
                "contents": (r.get("contents") or "").strip(),
                "article_type": r.get("article_type"),
            }
        )
    return rows


# ---------------- 1. 抽候选 ----------------
def step_candidates() -> None:
    docs = load_docs()
    df: Counter = Counter()
    title_df: Counter = Counter()
    sources: dict[str, set[str]] = defaultdict(set)
    evidence: dict[str, str] = {}
    surface_forms: dict[str, Counter] = defaultdict(Counter)

    per_doc: list[tuple[str, set[str], set[str]]] = []
    for d in docs:
        toks: dict[str, str] = {}
        tin: dict[str, str] = {}

        def put(raw: str, src: str) -> None:
            g = norm(raw)
            if not g or is_noise(g) or ". " in g:
                return
            k = g.lower()
            toks.setdefault(k, g)
            sources[k].add(src)
            surface_forms[k][g] += 1
            evidence.setdefault(k, d["id"])
            if g in d["title"]:
                tin.setdefault(k, g)

        text = d["title"] + "\n" + d["contents"]
        m = COLON.match(d["title"])
        if m:
            put(m.group(1), "colon_prefix")
        for pat, src in ((TITLE_CASE, "title_case"), (QUOTED, "quoted"), (UI_PATH, "ui_path"), (WIX_ANY, "wix_any")):
            for g in pat.findall(text):
                put(g if isinstance(g, str) else g[0], src)
        for v in VERSION.findall(text):
            put(v, "version")
        per_doc.append((d["id"], set(toks) - set(tin), set(tin)))

    for _doc_id, body, tin in per_doc:
        for k in body:
            df[k] += 1
        for k in tin:
            df[k] += 1
            title_df[k] += 1

    N = len(docs)
    out = []
    for k, n in df.items():
        surface = surface_forms[k].most_common(1)[0][0] if surface_forms[k] else k
        out.append(
            {
                "key": k,
                "surface": surface,
                "df": n,
                "title_df": title_df.get(k, 0),
                "idf": round(math.log((N - n + 0.5) / (n + 0.5) + 1), 3),
                "sources": sorted(sources.get(k, [])),
                "evidence": evidence.get(k, ""),
            }
        )
    out.sort(key=lambda x: (-x["df"], x["key"]))
    with CAND.open("w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    tiers = {
        "总候选": len(out),
        f"DF≥{MIN_DF}": sum(1 for r in out if r["df"] >= MIN_DF),
        f"DF≥5": sum(1 for r in out if r["df"] >= 5),
        f"DF≥20": sum(1 for r in out if r["df"] >= 20),
        f"DF>{MAX_DF_RATE:.0%}（要剔除）": sum(1 for r in out if r["df"] / N > MAX_DF_RATE),
        "出现在标题": sum(1 for r in out if r["title_df"] > 0),
        "含冒号前缀来源": sum(1 for r in out if "colon_prefix" in r["sources"]),
    }
    print(json.dumps({"N": N, **tiers}, ensure_ascii=False, indent=2))


# ---------------- 2. 清洗 ----------------
def step_clean() -> None:
    docs = load_docs()
    N = len(docs)
    cands = P.read_jsonl(CAND)
    kept, drop = [], Counter()
    for r in cands:
        n = r["df"]
        if n < MIN_DF:
            drop["df<2"] += 1
            continue
        if n / N > MAX_DF_RATE:
            drop["df>5%"] += 1
            continue
        if is_noise(r["surface"]):
            drop["noise"] += 1
            continue
        if len(r["key"].split()) > 4:
            drop["too_long"] += 1
            continue
        kept.append(r)

    # 变体归并：同 key、单复数、连字符差异 → 一组
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in kept:
        base = r["key"].rstrip("s") if r["key"].endswith("s") and len(r["key"]) > 4 else r["key"]
        base = base.replace("-", " ").replace("_", " ")
        groups[base].append(r)

    merged = []
    for base, members in groups.items():
        members.sort(key=lambda x: (-x["title_df"], -x["df"], len(x["surface"])))
        head = members[0]
        aliases = sorted({m["surface"] for m in members[1:] if m["surface"] != head["surface"]})
        srcs = sorted({s for m in members for s in m["sources"]})
        merged.append(
            {
                "key": base,
                "canonical": head["surface"],
                "aliases": aliases,
                "df": head["df"],
                "title_df": head["title_df"],
                "idf": head["idf"],
                "sources": srcs,
                "evidence": head["evidence"],
            }
        )
    merged.sort(key=lambda x: (-x["title_df"], -x["df"], x["canonical"]))
    with CLEAN.open("w", encoding="utf-8") as f:
        for r in merged:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps({"N": N, "候选": len(cands), "保留": len(merged), "丢弃": dict(drop)}, ensure_ascii=False, indent=2))


# ---------------- 3. 分类与分层 ----------------
VERB_HEADS = {
    "add", "adding", "cancel", "canceling", "cancelling", "view", "viewing", "edit", "editing",
    "delete", "deleting", "create", "creating", "change", "changing", "connect", "connecting",
    "disconnect", "manage", "managing", "use", "using", "create", "create", "upload", "uploading",
    "download", "downloading", "send", "sending", "update", "updating", "remove", "removing",
    "rename", "renaming", "duplicate", "duplicating", "import", "importing", "export", "exporting",
    "sort", "sorting", "filter", "filtering", "search", "searching", "check", "checking",
    "verify", "verifying", "enable", "enabling", "disable", "disabling", "allow", "allowing",
    "block", "blocking", "restore", "restoring", "recover", "recovering", "share", "sharing",
    "embed", "embedding", "customize", "customizing", "choose", "choosing", "select", "selecting",
    "understand", "understanding", "get", "getting", "start", "starting", "open", "opening",
    "close", "closing", "save", "saving", "publish", "publishing", "preview", "previewing",
    "assign", "assigning", "accept", "accepting", "process", "processing", "refund", "refunding",
    "charge", "charging", "pay", "paying", "purchase", "purchasing", "subscribe", "subscribing",
    "register", "registering", "reset", "resetting", "clear", "clearing", "archive", "archiving",
    "sync", "syncing", "integrate", "integrating", "install", "installing", "activate", "activating",
    "upgrade", "upgrading", "downgrade", "migrating", "transfer", "transferring", "schedule",
    "reschedule", "move", "moving", "hide", "hiding", "show", "showing", "drag", "stop", "stopping",
}
THIRD_PARTY_PAT = re.compile(
    r"\b(google|facebook|instagram|paypal|stripe|square|tiktok|youtube|mailchimp|zapier|shopify|"
    r"twitter|linkedin|pinterest|klaviyo|hubspot|quickbooks|fedex|dhl|meta platforms)\b",
    re.I,
)
GENERIC = {
    "your site", "your account", "your dashboard", "my site", "the site", "this site",
    "your store", "your page", "your business", "your customers", "your clients", "your wix site",
    "site dashboard", "wix dashboard", "your inbox", "your settings",
}

PRODUCT_HINT_TAILS = ("editor", "studio", "stores", "bookings", "blog", "restaurants", "events",
                      "payments", "video", "forum", "media", "members", "forms", "chat", "crm",
                      "analytics", "invoices", "pricing plans", "hotels", "music", "podcast")


def classify_type(term: str, product_lines: set[str]) -> tuple[str, str | None]:
    low = term.lower()
    if re.fullmatch(r"\d+\.\d+(\.\d+)?", term):
        return "version", None
    if "error" in low or re.search(r"\b[45]\d\d\b", term):
        return "error", None
    owner = None
    for pl in sorted(product_lines, key=len, reverse=True):
        if low == pl.lower() or low.startswith(pl.lower() + " ") or f" {pl.lower()} " in f" {low} ":
            owner = pl
            break
    if THIRD_PARTY_PAT.search(low):
        return "third_party", owner
    if owner and low == owner.lower():
        return "product_line", owner
    if owner:
        return "feature", owner
    if low.endswith(PRODUCT_HINT_TAILS) or "dashboard" in low or "settings" in low:
        return "feature", None
    return "term", None


def step_classify() -> None:
    cands = P.read_jsonl(CAND)
    clean = P.read_jsonl(CLEAN)
    # 产品线：冒号前缀来源、去掉 Request 后缀、DF≥3
    lines = {
        r["surface"]
        for r in cands
        if "colon_prefix" in r["sources"] and not r["surface"].lower().endswith("request") and r["df"] >= 3
    }
    out = []
    tier_count = Counter()
    for r in clean:
        t = r["canonical"]
        if t.lower() in GENERIC or t.lower().startswith("your "):
            continue
        toks = t.split()
        # 跨句/标签粘连：token 内部出现 小写+大写 接缝且长度>8
        if any(re.search(r"[a-z][A-Z]", tok) and len(tok) > 8 for tok in toks):
            continue
        # 动词原形开头且没有标题支撑
        if toks and toks[0].lower() in VERB_HEADS and r["title_df"] == 0:
            continue
        typ, owner = classify_type(t, lines)
        if r["title_df"] >= 3:
            tier = "core"
        elif r["title_df"] >= 1 and r["df"] >= 5:
            tier = "extended"
        elif r["df"] >= 5:
            tier = "extended"
        else:
            tier = "longtail"
        if "colon_prefix" in r["sources"] and r["df"] >= 3:
            tier = "core"
        tier_count[tier] += 1
        out.append({**r, "type": typ, "product_line": owner, "tier": tier, "status": "draft"})
    order = {"core": 0, "extended": 1, "longtail": 2}
    out.sort(key=lambda x: (order[x["tier"]], -x["title_df"], -x["df"], x["canonical"]))
    with TYPED.open("w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps({"产品线": len(lines), "保留": len(out), "分层": dict(tier_count),
                      "类型": dict(Counter(r["type"] for r in out))}, ensure_ascii=False, indent=2))


def step_review() -> None:
    rs = P.read_jsonl(TYPED)
    by_tier = defaultdict(list)
    for r in rs:
        by_tier[r["tier"]].append(r)
    L = []
    L.append("# 术语表抽检：第 4 步\n")
    L.append(f"源：`data/glossary/typed.jsonl`，共 {len(rs)} 条。")
    L.append("规则见 `src/build_glossary.py` 顶部注释；准入 7 条硬规则在 `RULES`/常量里。\n")
    L.append("## 分层\n")
    L.append("| 层 | 条数 | 判据 | 用途 |")
    L.append("|---|---:|---|---|")
    L.append(f"| core | {len(by_tier['core'])} | 标题出现≥3 次，或冒号前缀 | 约束补词、产品线检测 |")
    L.append(f"| extended | {len(by_tier['extended'])} | 标题≥1 且 DF≥5，或 DF≥5 | 词典兜底扩展 |")
    L.append(f"| longtail | {len(by_tier['longtail'])} | DF 2–4 | 只做匹配，不进 prompt |")
    L.append("")
    L.append("## 类型 × 层\n")
    L.append("| 类型 | core | extended | longtail |")
    L.append("|---|---:|---:|---:|")
    for t in ("product_line", "feature", "third_party", "error", "version", "term"):
        L.append(f"| {t} | {sum(1 for r in by_tier['core'] if r['type']==t)} | {sum(1 for r in by_tier['extended'] if r['type']==t)} | {sum(1 for r in by_tier['longtail'] if r['type']==t)} |")
    L.append("")
    L.append("## core 全表（需人工过一遍）\n")
    for typ in ("product_line", "feature", "third_party", "error", "term"):
        sub = [r for r in by_tier["core"] if r["type"] == typ]
        if not sub:
            continue
        L.append(f"### {typ}（{len(sub)}）\n")
        L.append("| canonical | 标题次数 | DF | 产品线 | 别名 |")
        L.append("|---|---:|---:|---|---|")
        for r in sub:
            L.append(f"| {r['canonical']} | {r['title_df']} | {r['df']} | {r['product_line'] or ''} | {', '.join(r['aliases'])} |")
        L.append("")
    L.append("## extended 抽样 40\n")
    ext = by_tier["extended"]
    step = max(1, len(ext) // 40)
    for r in ext[::step][:40]:
        L.append(f"- {r['canonical']}（t{r['title_df']} / df{r['df']} / {r['type']}）")
    L.append("\n## longtail 抽样 30\n")
    lt = by_tier["longtail"]
    step = max(1, len(lt) // 30)
    for r in lt[::step][:30]:
        L.append(f"- {r['canonical']}（df{r['df']}）")
    L.append("\n## 已知噪声模式（待第 5 步处理）\n")
    L.append("- `Includes Workaround` 类：Wix 标题模板残留，不是术语")
    L.append("- `Allowing Visitors` / `Using Member Badges`：标题里的动作描述，对检索有用但不是术语，建议保留但标 type=title_phrase")
    L.append("- `Using Multi` / `Sending Data`：截断或过泛，应删")
    L.append("- `Wix Store` vs `Wix Stores`、`Wix FAQ` vs `Wix FAQ App`：应合并为别名组")
    (GL / "REVIEW.md").write_text("\n".join(L), encoding="utf-8")
    print(json.dumps({"written": str(GL / "REVIEW.md"), "core": len(by_tier["core"]),
                      "extended": len(by_tier["extended"]), "longtail": len(by_tier["longtail"])},
                     ensure_ascii=False, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", required=True, choices=["candidates", "clean", "classify", "review", "export"])
    a = ap.parse_args()
    {"candidates": step_candidates, "clean": step_clean, "classify": step_classify, "review": step_review}[a.step]()


if __name__ == "__main__":
    main()
