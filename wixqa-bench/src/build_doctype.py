"""用 DeepSeek-V4.1-Flash 给 6221 篇文章打“文档类型”先验。

类型（互斥）：
- howto        步骤/操作指南（Click X → Select Y）
- troubleshoot 排障/错误修复
- overview     产品总览/介绍/FAQ 汇总
- marketing    营销/活动/增长建议
- policy       政策/规则/计费/合规说明
- reference    列表/对照表/术语/规格

用途：给“总览页打不过具体页”的题（0009/0066）加类型先验；本身不改变检索，只是候选特征。

用法：
    python src/build_doctype.py            # 全量
    python src/build_doctype.py --limit 50 # 冒烟
"""
from __future__ import annotations

import argparse
import json
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "cache" / "doctype_deepseek.jsonl"
META = ROOT / "data" / "cache" / "doctype_deepseek.meta.json"
MODEL = "deepseek-ai/DeepSeek-V4.1-Flash"
URL = "https://api.siliconflow.cn/v1/chat/completions"
LABELS = ["howto", "troubleshoot", "overview", "marketing", "policy", "reference"]

SYSTEM = "You classify Wix Help Center articles by rhetorical type. Reply with JSON only, no prose."
USER = """Classify each article into exactly one type:
- howto: step-by-step instructions to do something
- troubleshoot: fixing an error, bug, or something not working
- overview: product introduction, feature summary, or FAQ hub
- marketing: promotion, campaign, growth, or business advice
- policy: rules, billing, eligibility, legal or compliance
- reference: list, comparison table, glossary, or specifications

Articles:
{items}

Reply as a JSON array, one object per article: [{{"i":0,"t":"howto"}}, ...]. Use only the six type names."""


def load_key() -> str:
    for line in (ROOT.parent / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("SILICONFLOW_API_KEY="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("未找到 SILICONFLOW_API_KEY")


def call(batch: list[dict], key: str, retries: int = 5) -> tuple[list[dict], dict]:
    items = "\n".join(
        f'{i}. title: {b["title"]}\n   snippet: {b["snippet"]}' for i, b in enumerate(batch)
    )
    body = {
        "model": MODEL,
        "temperature": 0,
        "max_tokens": 400,
        "enable_thinking": False,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": USER.format(items=items)},
        ],
    }
    req = urllib.request.Request(
        URL,
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.loads(r.read())
            txt = (data["choices"][0]["message"].get("content") or "").strip()
            m = re.search(r"\[[\s\S]*\]", txt)
            arr = json.loads(m.group()) if m else []
            by_i = {int(x["i"]): str(x["t"]).strip().lower() for x in arr if "i" in x and "t" in x}
            out = []
            for i, b in enumerate(batch):
                lab = by_i.get(i, "overview")
                out.append({"article_id": b["article_id"], "title": b["title"], "label": lab if lab in LABELS else "overview"})
            return out, data.get("usage", {})
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(min(20, 1.8**attempt))
                continue
            raise
        except Exception:
            if attempt < retries - 1:
                time.sleep(min(20, 1.8**attempt))
                continue
            raise
    return [], {}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--batch", type=int, default=10)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    rows = [json.loads(l) for l in (RAW / "wix_kb_corpus.jsonl").open(encoding="utf-8") if l.strip()]
    if args.limit:
        rows = rows[: args.limit]
    done = {json.loads(l)["article_id"] for l in OUT.open(encoding="utf-8")} if OUT.exists() else set()
    todo = [r for r in rows if str(r["id"]) not in done]
    print(f"文章 {len(rows)} | 已有 {len(done)} | 待跑 {len(todo)}")

    batches = []
    for s in range(0, len(todo), args.batch):
        chunk = todo[s : s + args.batch]
        batches.append(
            [
                {
                    "article_id": str(r["id"]),
                    "title": (r.get("title") or "").strip(),
                    "snippet": re.sub(r"\s+", " ", (r.get("contents") or ""))[:160],
                }
                for r in chunk
            ]
        )

    key = load_key()
    t0 = time.time()
    n = 0
    with OUT.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(call, b, key) for b in batches]
        for fu in as_completed(futs):
            out, _ = fu.result()
            for r in out:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            fh.flush()
            n += 1
            if n % 20 == 0:
                print(f"  batch {n}/{len(batches)} {time.time()-t0:.0f}s", flush=True)

    allrows = [json.loads(l) for l in OUT.open(encoding="utf-8") if l.strip()]
    from collections import Counter

    dist = Counter(r["label"] for r in allrows)
    META.write_text(
        json.dumps(
            {"model": MODEL, "n": len(allrows), "labels": LABELS, "dist": dist, "built_at": time.strftime("%Y-%m-%d %H:%M")},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"完成 {len(allrows)} 篇 | {time.time()-t0:.0f}s | 分布 {dict(dist)}")


if __name__ == "__main__":
    main()
