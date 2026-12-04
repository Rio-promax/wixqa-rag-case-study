"""评估专家库路由器的召回率、阈值分布与误命中情况，并测试实时问句向量路由。

用法：
    python src/eval_expert_router.py
    python src/eval_expert_router.py --live-test
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config as C  # noqa: E402
from expert_router import ExpertKBRouter  # noqa: E402


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    ap = argparse.ArgumentParser(description="评估专家库路由器")
    ap.add_argument("--kb-dir", default=str(C.DATA_DIR / "expert_kb"))
    ap.add_argument("--live-test", action="store_true", help="额外测试一条不在缓存中的改写问句（调用 BAAI/bge-m3 API）")
    args = ap.parse_args()

    router = ExpertKBRouter(kb_dir=args.kb_dir, threshold=0.85)
    kb_qs = {rec["question"]: rec for rec in router.records}

    # 1. 专家库原题回测（应 100% 精准命中对应 qid）
    exact_hits = 0
    for rec in router.records:
        res = router.route(rec["question"], threshold=0.85)
        if res.hit and res.matched and res.matched.qid == rec["qid"]:
            exact_hits += 1
    print(f"[1] 专家库原题回测: {exact_hits}/{len(router.records)} 精准命中 (sim >= 0.85)")

    # 2. 非入库题阈值扫描（183 题 = 103 dev 正常题 + 80 holdout80）
    raw_rows = load_jsonl(C.RAW_DIR / "wixqa_expertwritten.jsonl")
    other_rows = [r for r in raw_rows if r["question"] not in kb_qs]
    other_results = [router.route(r["question"], threshold=0.85, top_k=1) for r in other_rows]

    print(f"\n[2] 非入库题（n={len(other_rows)}）阈值扫描:")
    for th in (0.80, 0.82, 0.85, 0.86, 0.88, 0.90, 0.95):
        hits = [res for res in other_results if res.top_similarity >= th]
        print(f"  threshold={th:.2f} -> 命中 {len(hits)}/{len(other_rows)} ({len(hits)/len(other_rows)*100:.1f}%)")

    print("\n[3] 非入库题 Top-5 最高相似度样本:")
    for r, res in sorted(zip(other_rows, other_results), key=lambda x: -x[1].top_similarity)[:5]:
        c = res.candidates[0]
        print(f"  sim={c.similarity:.4f} | Q: {r['question'][:65]}")
        print(f"             -> KB({c.qid}): {c.question[:65]}")

    # 3. 实时改写问句测试（验证线上新问题不命中缓存时的 API 向量化 + 路由）
    if args.live_test:
        paraphrases = [
            ("How do I rename my website links in Wix?", "expertwritten-0126"),
            ("Why can't I resize my image in a new section of the Wix editor?", "expertwritten-0196"),
            ("How do I add a custom domain to my Wix site?", None),
        ]
        print("\n[4] 实时改写问句 API 向量路由测试 (threshold=0.85):")
        for q, expected_qid in paraphrases:
            res = router.route(q, threshold=0.85, top_k=2)
            top = res.candidates[0]
            print(
                f"  route={res.route:12s} | sim={res.top_similarity:.4f} | top={top.qid} "
                f"| expected={expected_qid or 'RAG_PIPELINE'} | latency={res.latency_ms}ms | Q: {q}"
            )


if __name__ == "__main__":
    main()
