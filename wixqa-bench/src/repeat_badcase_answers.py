"""B2：在 R38-B / R39 各自的完整输入上，用原作答模型各独立生成 3 次（2 题 × 2 臂 × 3 = 12 次）。

固定：gpt-6.1-sol @ WAN（https://api.dwai.cloud/v1）、deep_v2_struct、max_tokens=1500、bypass。
每题两套输入直接从历史 ctx 缓存抽单行重建，逐字不改；--no-judge 不产生任何评委调用。
每次作答写独立 jsonl，绝不覆盖历史 runs。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "runs" / "41_offline_penalty_diag"
PY = ROOT / ".venv312" / "Scripts" / "python.exe"
RUNNER = ROOT / "src" / "run_agent13.py"
CTX = {
    "B": ROOT / "data/cache/ctx_v4_7_compact_struct_p60v2.jsonl",
    "R39": ROOT / "data/cache/ctx_v4_8_anchor_struct_p60v2.jsonl",
}
QIDS = ["expertwritten-0056", "expertwritten-0181"]
# R38-B 记录 thinking=auto、R39 记录 thinking=off；runner 中 auto/off 均为关闭思考，按记录值复现。
THINKING = {"B": "auto", "R39": "off"}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    base = os.environ.get("WAN_BASE_URL", "").strip()
    key = os.environ.get("WAN_API_KEY", "").strip()
    if not base or not key:
        raise SystemExit("缺少 WAN_BASE_URL / WAN_API_KEY，拒绝复现")
    manifest = []
    for qid in QIDS:
        short = qid[-4:]
        qfile = OUT / f"qid_{short}.txt"
        qfile.write_text(qid + "\n", encoding="utf-8")
        for arm, src in CTX.items():
            row = next(json.loads(l) for l in src.open(encoding="utf-8") if json.loads(l)["qid"] == qid)
            sub = OUT / f"ctx_sub_{short}_{arm}.jsonl"
            sub.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
            for rep in range(1, 4):
                rel = f"41_offline_penalty_diag/repeat_{short}_{arm}_r{rep}.jsonl"
                log = OUT / f"repeat_{short}_{arm}_r{rep}.log"
                cmd = [
                    str(PY), str(RUNNER),
                    "--ctx-file", str(sub),
                    "--qids-file", str(qfile),
                    "--answer-model", "gpt-6.1-sol",
                    "--prompt-mode", "deep_v2_struct",
                    "--max-tokens", "1500",
                    "--escalation", "bypass",
                    "--thinking", THINKING[arm],
                    "--no-judge", "--workers", "1",
                    "--out", rel,
                ]
                env = dict(os.environ)
                env["WB_ANSWER_BASE"] = base
                env["WB_ANSWER_KEY"] = key
                print(f"[run] {short} {arm} r{rep}", flush=True)
                proc = subprocess.run(cmd, cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=300)
                log.write_text(proc.stdout + "\n--- STDERR ---\n" + proc.stderr, encoding="utf-8")
                outp = ROOT / "runs" / rel
                recs = [json.loads(l) for l in outp.open(encoding="utf-8") if l.strip()] if outp.exists() else []
                ok = proc.returncode == 0 and len(recs) == 1 and bool(recs[0].get("answer")) and not recs[0].get("error")
                manifest.append({
                    "qid": qid, "arm": arm, "rep": rep, "ok": ok, "exit": proc.returncode,
                    "out": str(outp.relative_to(ROOT)), "log": str(log.relative_to(ROOT)),
                    "prompt_chars": recs[0].get("prompt_chars") if recs else None,
                    "answer_chars": len(recs[0].get("answer") or "") if recs else None,
                })
                if not ok:
                    print(f"[FAIL] {short} {arm} r{rep}: exit={proc.returncode} recs={len(recs)}", flush=True)
    (OUT / "repeat_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[done] {sum(m['ok'] for m in manifest)}/12 ok -> {OUT/'repeat_manifest.json'}")


if __name__ == "__main__":
    main()
