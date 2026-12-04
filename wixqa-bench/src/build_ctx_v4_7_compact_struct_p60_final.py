"""R47 · 为 probe60 按 R38 Arm B / R46 终版 Top-3 规则补建 v4.7 上下文（新缓存，绝不覆盖旧缓存）。

既有 ctx_v4_7_compact_struct_p60.jsonl 是早期 Top-1~2 版本，与终版 Top-1~3 规则不同；
本脚本直接复用已冻结并验证过的 build_ctx_v4_7_compact_struct_p60v2.py 全部逻辑，
只替换输入题集/输入 v4.4 缓存与输出路径，保证规则逐字一致。

输出：data/cache/ctx_v4_7_compact_struct_p60_final.jsonl
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import build_ctx_v4_7_compact_struct_p60v2 as B  # noqa: E402

B.CTX_V44 = ROOT / "data" / "cache" / "ctx_v4_4_p60.jsonl"
B.PROBE_PATH = ROOT / "runs" / "index" / "probe60.jsonl"
B.OUT_PATH = ROOT / "data" / "cache" / "ctx_v4_7_compact_struct_p60_final.jsonl"


if __name__ == "__main__":
    if B.OUT_PATH.exists():
        raise SystemExit(f"拒绝覆盖已有缓存：{B.OUT_PATH}")
    B.main()
