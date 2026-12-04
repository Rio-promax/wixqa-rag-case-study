"""批量跑 WixQA 并记录答案 / 耗时 / token / 检索上下文。

用法：
    python run_eval.py --subset expertwritten --limit 20          # 冒烟测试
    python run_eval.py --subset expertwritten --retriever bm25    # 全量 200 题
    python run_eval.py --subset simulated --retriever dense --judge-model gpt-4o

输出：out/<subset>_<retriever>.jsonl（每题一行，可断点续跑）
"""
from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor

import config as C
import corpus
import metrics
from agent_adapter import SupportAgent


def _load_done(path) -> set[str]:
    done = set()
    if path.exists():
        with path.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    try:
                        done.add(json.loads(line)["qid"])
                    except Exception:  # noqa: BLE001
                        pass
    return done


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--subset", default="expertwritten", choices=list(corpus.QA_SUBSETS))
    ap.add_argument("--retriever", default=C.RETRIEVER, choices=["bm25", "dense"])
    ap.add_argument("--k", type=int, default=C.TOP_K)
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 题，0=全量")
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--no-judge", action="store_true", help="只跑 agent，不调 judge（省 token）")
    ap.add_argument("--judge-model", default=C.JUDGE_MODEL)
    ap.add_argument("--workers", type=int, default=C.JUDGE_WORKERS)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    # legacy 脚手架：输出统一落到 runs/legacy/，不污染正式实验目录
    out_path = (
        C.RUNS_DIR / "legacy" / args.out
        if args.out
        else C.RUNS_DIR / "legacy" / f"{args.subset}_{args.retriever}.jsonl"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)

    qa = corpus.load_qa(args.subset)
    qa = qa[args.offset : (args.offset + args.limit) if args.limit else None]
    done = _load_done(out_path)
    todo = [q for q in qa if q["qid"] not in done]
    print(f"[data] {args.subset}: {len(qa)} 题，已完成 {len(done)}，本次跑 {len(todo)}")
    if not todo:
        print("没有待跑题目，直接看报告：python report.py --path", out_path)
        return

    agent = SupportAgent(retriever_kind=args.retriever, k=args.k)

    judge_client = None if args.no_judge else C.make_client()

    # ---- 阶段 1：逐题跑 agent（串行，保证延迟测量干净）---- #
    results: list[dict] = []
    t0 = time.perf_counter()
    with out_path.open("a", encoding="utf-8") as fout:
        for i, item in enumerate(todo, 1):
            res = agent.answer(item).to_json()
            results.append(res)
            fout.write(json.dumps(res, ensure_ascii=False) + "\n")
            fout.flush()
            flag = "ESC" if res["escalation_triggered"] else "   "
            print(
                f"[{i}/{len(todo)}] {flag} {res['latency_ms'].get('total', 0):>7.0f}ms "
                f"{res['usage'].get('total_tokens', 0):>5}tok  {item['question'][:60]}"
            )
    elapsed = time.perf_counter() - t0
    print(f"[agent] 完成 {len(results)} 题，用时 {elapsed:.1f}s（均 {elapsed/max(1,len(results)):.1f}s/题）")

    # ---- 阶段 2：算指标（judge 并发）---- #
    if judge_client is None:
        print("[judge] 已跳过 LLM 评审，只算词重叠 + 检索指标")
        scored = [metrics.score_cheap(r) for r in results]
    else:
        print(f"[judge] 使用 {args.judge_model}，并发 {args.workers}")
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            scored = list(
                pool.map(lambda r: metrics.score_item(judge_client, r, args.judge_model), results)
            )

    # 指标写回同一个 jsonl（重写文件，保留此前已完成的记录）
    all_recs: dict[str, dict] = {}
    if out_path.exists():
        with out_path.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    all_recs[rec["qid"]] = rec
    for rec in scored:
        all_recs[rec["qid"]] = rec
    with out_path.open("w", encoding="utf-8") as f:
        for qid in all_recs:
            f.write(json.dumps(all_recs[qid], ensure_ascii=False) + "\n")

    m = [s["metrics"] for s in scored]
    for key, label in (
        ("factuality", "Factuality"),
        ("context_recall", "Context Recall"),
        ("retrieval_hit", "检索全命中率"),
    ):
        vals = [x.get(key) for x in m if x.get(key) is not None]
        if vals:
            print(f"[score] {label:<16} {sum(vals)/len(vals):.3f}  (n={len(vals)})")

    print(f"\n结果已写入 {out_path}")
    print(f"生成报告：python report.py --path {out_path}")


if __name__ == "__main__":
    main()
