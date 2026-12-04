"""CA1 向量装配：复用未合并块的旧向量，只对 8,285 个合并块调 BGE-M3。

用法：
    python src/embed_ca1.py
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

import embed_bge_m3 as E

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache"
CHUNKS = CACHE / "chunks_ca1_250.jsonl"
OLD_VEC = CACHE / "emb_bge_m3_250_75185"
OUT = CACHE / "emb_ca1_250"
BATCH = 32


def main() -> None:
    rows = [json.loads(l) for l in CHUNKS.open(encoding="utf-8") if l.strip()]
    old_meta = json.loads(OLD_VEC.with_suffix(".meta.json").read_text(encoding="utf-8"))
    old = np.fromfile(OLD_VEC.with_suffix(".f32"), dtype="float32").reshape(old_meta["n"], old_meta["dim"])
    dim = old_meta["dim"]
    n = len(rows)
    print(f"CA1 {n} 块 | 旧向量 {old.shape} | 需重算 {sum(1 for r in rows if r['reuse_idx'] is None)}")

    V = np.zeros((n, dim), dtype="float32")
    reuse_pos = np.array([i for i, r in enumerate(rows) if r["reuse_idx"] is not None], dtype="int64")
    reuse_src = np.array([rows[i]["reuse_idx"] for i in reuse_pos], dtype="int64")
    V[reuse_pos] = old[reuse_src]
    del old

    todo = [(i, r["text"]) for i, r in enumerate(rows) if r["reuse_idx"] is None]
    key = E.load_key()
    base = E.DEFAULT_BASE
    done = 0

    t0 = time.time()
    for s in range(0, len(todo), BATCH):
        part = todo[s : s + BATCH]
        vecs = E.embed_batch([t for _, t in part], key, base, "BAAI/bge-m3")
        for (i, _), v in zip(part, vecs):
            V[i] = np.asarray(v, dtype="float32")
        done += len(part)
        if done % 320 < BATCH:
            print(f"  {done}/{len(todo)} {time.time()-t0:.0f}s", flush=True)

    OUT.with_suffix(".f32").write_bytes(V.tobytes())
    meta = {
        "model": "BAAI/bge-m3",
        "n": n,
        "dim": dim,
        "chunks": CHUNKS.name,
        "reused": int(len(reuse_pos)),
        "embedded": len(todo),
        "elapsed_s": round(time.time() - t0, 1),
    }
    OUT.with_suffix(".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n完成 {n}×{dim} | 重算 {len(todo)} | {meta['elapsed_s']}s → {OUT.with_suffix('.f32')}")


if __name__ == "__main__":
    main()
