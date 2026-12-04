"""全局配置。所有参数都可用环境变量覆盖，便于做消融而不改代码。"""
from __future__ import annotations

import os
from pathlib import Path

# 代码在 src/ 下，项目根是上一级。所有数据/运行记录的路径都从 ROOT 出发，
# 这样无论从哪个工作目录启动 `python src/xxx.py` 都不会写错地方。
ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
AGENT_DIR = ROOT / "agent"
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
CACHE_DIR = DATA_DIR / "cache"
RUNS_DIR = ROOT / "runs"
OUT_DIR = RUNS_DIR  # 兼容旧引用；新代码请直接用 RUNS_DIR

for _d in (DATA_DIR, RAW_DIR, CACHE_DIR, RUNS_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def _env_int(key: str, default: int) -> int:
    return int(os.getenv(key, default))


def _env_float(key: str, default: float) -> float:
    return float(os.getenv(key, default))


# ---------------- 检索 ----------------
# agent 13 原始值是 chunk_size=200 / overlap=20 / k=3。
# 200 字符对 Wix 的帮助中心文章太碎（一篇文章会被切成几十块，语义被截断），
# 这里默认放到 1000 字符；k 用 5 是为了和 WixQA 论文基线（top-5）可比。
CHUNK_SIZE = _env_int("WB_CHUNK_SIZE", 1000)
CHUNK_OVERLAP = _env_int("WB_CHUNK_OVERLAP", 150)
TOP_K = _env_int("WB_TOP_K", 5)
RETRIEVER = os.getenv("WB_RETRIEVER", "bm25")  # bm25 | dense
EMBED_MODEL = os.getenv("WB_EMBED_MODEL", "text-embedding-3-small")

# ---------------- 生成 ----------------
# agent 13 原始值：gpt-4o-mini / temperature=0.2
ANSWER_MODEL = os.getenv("WB_ANSWER_MODEL", "gpt-4o-mini")
ANSWER_TEMPERATURE = _env_float("WB_ANSWER_TEMPERATURE", 0.2)
ANSWER_MAX_TOKENS = _env_int("WB_ANSWER_MAX_TOKENS", 800)

# ---------------- 接入方式 ----------------
# 走 OpenAI 兼容接口。阿里云百炼填：
#   OPENAI_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
#   WB_ANSWER_MODEL=qwen-flash
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()


def make_client():
    """统一的 client 工厂，兼容官方 OpenAI 与任何 OpenAI 兼容网关。"""
    from openai import OpenAI

    kwargs = {}
    if OPENAI_BASE_URL:
        kwargs["base_url"] = OPENAI_BASE_URL
    return OpenAI(**kwargs)

# ---------------- 评审 ----------------
# 必须和被测模型不同，否则有 self-preference 偏差（WixQA 论文用 GPT-4o 当 judge）
JUDGE_MODEL = os.getenv("WB_JUDGE_MODEL", "gpt-4o")
JUDGE_WORKERS = _env_int("WB_JUDGE_WORKERS", 4)

# ---------------- 行为开关 ----------------
# agent 13 的关键词升级逻辑会拦掉 WixQA 里所有含 charge/refund/billing 的题，
# 直接返回"已转人工 + 工单号"，Factuality 必然为 0。评测时默认关闭，但会记录是否会触发。
ESCALATION_ENABLED = os.getenv("WB_ESCALATION", "off").lower() in ("on", "1", "true")

# 每题独立 state，不跨题累积对话（WixQA 全是单轮，多轮会让 token/延迟不可比）
MAX_TURNS = _env_int("WB_MAX_TURNS", 1)
