"""A3：只从节名生成"用户会怎么问"，不看正文。

输入 data/cache/chunks_ca2_section.jsonl（21,503 节）
输出 data/cache/section_questions.jsonl  每行 {sec_id, qs:[...]}

每批 8 个节名调一次模型，4 并发，可断点续跑。

用法：
    python src/gen_section_questions.py --workers 4 --batch 8
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import config as C  # noqa: E402

CACHE = ROOT / "data" / "cache"

PROMPT = """You write search queries for a help center. For each section title below, write 3 short questions (max 12 words each) that a real user would type and that this section answers.
Rules: use casual user wording; do not copy the title verbatim; each question must be answerable by that section.
Return STRICT JSON only: {"<id>": ["q1","q2","q3"], ...}

Sections:
__SECTIONS__
"""


def parse_json(txt: str) -> dict:
    t = txt.strip()
    t = re.sub(r"^```(?:json)?|```$", "", t, flags=re.M).strip()
    m = re.search(r"\{.*\}", t, re.S)
    if m:
        t = m.group(0)
    return json.loads(t)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--model", default="qwen3.7-flash")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--base-url", default="", help="给了就用这个 OpenAI 兼容端点（如硅基流动）")
    ap.add_argument("--key-env", default="SILICONFLOW_API_KEY")
    ap.add_argument("--out", default="data/cache/section_questions.jsonl")
    args = ap.parse_args()

    secs = [json.loads(l) for l in (CACHE / "chunks_ca2_section.jsonl").open(encoding="utf-8") if l.strip()]
    if args.limit:
        secs = secs[: args.limit]
    titles = []
    for r in secs:
        p = r["path"]
        titles.append((r["sec_id"], p.split(" > ")[-1].strip()))

    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    done: dict[str, list[str]] = {}
    if out.exists():
        for l in out.open(encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                done[r["sec_id"]] = r["qs"]
    todo = [t for t in titles if t[0] not in done]
    print(f"节 {len(titles)} | 已有 {len(done)} | 待生成 {len(todo)}", flush=True)

    if args.base_url:
        import os

        from openai import OpenAI

        key = os.environ.get(args.key_env, "")
        if not key:
            for line in (ROOT.parent / ".env").read_text(encoding="utf-8").splitlines():
                if line.startswith(args.key_env + "="):
                    key = line.split("=", 1)[1].strip()
                    break
        client = OpenAI(api_key=key, base_url=args.base_url)
    else:
        client = C.make_client()
    lock = threading.Lock()
    errs = [0]

    def work(chunk: list[tuple[str, str]]) -> list[dict]:
        body = "\n".join(f"{sid}: {title}" for sid, title in chunk)
        last: Exception | None = None
        for attempt in range(6):
            try:
                r = client.chat.completions.create(
                    model=args.model,
                    messages=[{"role": "user", "content": PROMPT.replace("__SECTIONS__", body)}],
                    temperature=0.7,
                    max_tokens=min(4000, 140 * len(chunk) + 200),
                )
                data = parse_json(r.choices[0].message.content or "")
                res = []
                for sid, _ in chunk:
                    qs = data.get(sid) or []
                    qs = [q.strip() for q in qs if isinstance(q, str) and q.strip()][:3]
                    if qs:
                        res.append({"sec_id": sid, "qs": qs, "model": args.model})
                return res
            except Exception as e:  # noqa: BLE001
                last = e
                msg = str(e)
                if "429" in msg or "rate limit" in msg.lower():
                    time.sleep(min(30, 2.0 ** attempt))
                    continue
                raise
        raise last if last else RuntimeError("未知失败")

    batches = [todo[i : i + args.batch] for i in range(0, len(todo), args.batch)]
    t0 = time.time()
    n = 0
    with out.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(work, b): b for b in batches}
        for fu in as_completed(futs):
            b = futs[fu]
            try:
                res = fu.result()
            except Exception as e:  # noqa: BLE001
                errs[0] += 1
                print(f"  批次失败 {b[0][0]}: {str(e)[:80]}", flush=True)
                continue
            with lock:
                for rec in res:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
            n += 1
            if n % 40 == 0:
                print(f"  批次 {n}/{len(batches)} {time.time()-t0:.0f}s 失败 {errs[0]}", flush=True)

    total = sum(1 for _ in out.open(encoding="utf-8"))
    print(f"完成：{total} 节有问句 | 失败批次 {errs[0]} | {time.time()-t0:.0f}s → {out}")


if __name__ == "__main__":
    main()
