"""用硅基流动免费档 BAAI/bge-m3 给块清单建向量（纯标准库，不依赖 numpy/openai）。

- 输入：src/chunk_h2.py --out 产出的块清单 jsonl
- 输出：<out>.f32（n × 1024 的 float32 裸文件）+ <out>.meta.json
        读取方式：np.fromfile(路径, dtype="float32").reshape(n, dim)
- 断点续跑：按 part 文件切块，已完成的 part 直接跳过
- 计费：免费档，0 元；受 RPM 限制，失败退避重试

用法：
    python src/embed_bge_m3.py --chunks data/cache/chunks_h2_800_1500.jsonl \
        --out data/cache/emb_bge_m3_h2_26774 --sample 200
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ENV = Path(__file__).resolve().parent.parent.parent / ".env"
DEFAULT_BASE = "https://api.siliconflow.cn/v1"
DEFAULT_MODEL = "BAAI/bge-m3"


def load_key() -> str:
    key = os.environ.get("SILICONFLOW_API_KEY")
    if key:
        return key
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8").splitlines():
            if line.startswith("SILICONFLOW_API_KEY="):
                return line.split("=", 1)[1].strip()
    raise SystemExit("未找到 SILICONFLOW_API_KEY（环境变量或 .env）")


def embed_batch(texts: list[str], key: str, base: str, model: str, retries: int = 10) -> list[list[float]]:
    body = json.dumps({"model": model, "input": texts, "encoding_format": "float"}).encode()
    req = urllib.request.Request(
        f"{base}/embeddings",
        data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.loads(r.read())
            items = sorted(data["data"], key=lambda d: d["index"])
            return [d["embedding"] for d in items]
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "ignore")[:300]
            except Exception:
                pass
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                # 429 是 TPM 限流：固定等 20s 让窗口滑过去；5xx 用指数退避
                time.sleep(20.0 if e.code == 429 else min(30, 1.8 ** attempt))
                continue
            # 400 多为单条输入触发的格式/长度问题：对半拆批定位，避免整轮失败
            if e.code == 400 and len(texts) > 1:
                mid = len(texts) // 2
                return embed_batch(texts[:mid], key, base, model, retries) + embed_batch(
                    texts[mid:], key, base, model, retries
                )
            raise RuntimeError(f"HTTP {e.code}: {detail}") from e
        except Exception:
            if attempt < retries - 1:
                time.sleep(min(30, 1.8 ** attempt))
                continue
            raise
    raise RuntimeError("重试耗尽")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunks", required=True)
    ap.add_argument("--out", required=True, help="输出前缀，不带扩展名")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--base", default=os.environ.get("SILICONFLOW_BASE_URL", DEFAULT_BASE))
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--part", type=int, default=1600, help="每个 part 文件的块数")
    ap.add_argument("--sample", type=int, default=0, help=">0 时只跑前 N 块，用于压测")
    args = ap.parse_args()

    rows = [json.loads(l) for l in Path(args.chunks).open(encoding="utf-8") if l.strip()]
    if args.sample:
        rows = rows[: args.sample]
    n = len(rows)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    key = load_key()
    print(f"模型 {args.model} | 块 {n} | batch={args.batch} workers={args.workers} part={args.part}")

    # 探维度
    t0 = time.time()
    first = embed_batch([rows[0]["text"][:6000]], key, args.base, args.model)
    dim = len(first[0])
    print(f"维度 {dim} | 首条延迟 {time.time()-t0:.2f}s")

    parts = [(s, min(s + args.part, n)) for s in range(0, n, args.part)]
    todo = [(a, b, out.with_suffix(f".part{i:04d}.f32")) for i, (a, b) in enumerate(parts)]
    todo = [t for t in todo if not (t[2].exists() and t[2].stat().st_size == (t[1] - t[0]) * dim * 4)]
    print(f"part 共 {len(parts)} 个，待跑 {len(todo)} 个")

    lock = threading.Lock()
    done = [0]

    def work(a: int, b: int, path: Path) -> None:
        buf = []
        for s in range(a, b, args.batch):
            texts = [rows[i]["text"][:6000] for i in range(s, min(s + args.batch, b))]
            for vec in embed_batch(texts, key, args.base, args.model):
                if len(vec) != dim:
                    raise SystemExit(f"维度不一致：{len(vec)} != {dim}")
                buf.extend(vec)
        with open(path, "wb") as f:
            f.write(__import__("array").array("f", buf).tobytes())
        with lock:
            done[0] += b - a
            print(f"  {done[0]}/{sum(t[1]-t[0] for t in todo)} 块完成", end="\r")

    errors: list[BaseException] = []

    def guarded(a, b, p):
        try:
            work(a, b, p)
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    queue = list(todo)
    idx = 0

    def runner():
        nonlocal idx
        while True:
            with lock:
                if idx >= len(queue) or errors:
                    return
                a, b, p = queue[idx]
                idx += 1
            guarded(a, b, p)

    t0 = time.time()
    threads = [threading.Thread(target=runner, daemon=True) for _ in range(args.workers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if errors:
        print(f"\n失败：{errors[0]}", file=sys.stderr)
        sys.exit(1)

    # 合并 part
    with open(out.with_suffix(".f32"), "wb") as f:
        for i, (a, b) in enumerate(parts):
            p = out.with_suffix(f".part{i:04d}.f32")
            f.write(p.read_bytes())
    meta = {
        "model": args.model,
        "n": n,
        "dim": dim,
        "chunks": str(Path(args.chunks).name),
        "bytes": n * dim * 4,
        "elapsed_s": round(time.time() - t0, 1),
    }
    out.with_suffix(".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n完成 {n}×{dim} | {meta['elapsed_s']}s → {out.with_suffix('.f32')}")


if __name__ == "__main__":
    main()
