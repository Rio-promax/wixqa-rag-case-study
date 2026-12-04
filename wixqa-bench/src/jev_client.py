"""TypeSafe AI JEV (`POST /api/v1/decide`) 客户端与块级剪枝打分封装。"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT.parent / ".env"
DEFAULT_JEV_URL = "https://jevtypesafeai.com/api/v1/decide"

_tls = threading.local()


def _read_dotenv() -> dict[str, str]:
    """从工作区根 .env 读取键值对。"""
    out: dict[str, str] = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip().strip("\"'")
    return out


def load_jev_config() -> tuple[str, str]:
    """读取 JEV_API_KEY 与 JEV_API_URL（环境变量优先，其次工作区根 .env）。"""
    env = _read_dotenv()
    key = os.environ.get("JEV_API_KEY") or env.get("JEV_API_KEY", "")
    url = (
        os.environ.get("JEV_API_URL")
        or env.get("JEV_API_URL")
        or DEFAULT_JEV_URL
    ).strip()
    if not key:
        raise SystemExit("未找到 JEV_API_KEY（系统环境变量或 ../.env）")
    return key, url


def _get_httpx_client(timeout: float = 30.0) -> httpx.Client:
    cli = getattr(_tls, "client", None)
    if cli is None or cli.is_closed:
        cli = httpx.Client(trust_env=False, timeout=timeout)
        _tls.client = cli
    return cli


def jev_decide(
    state: Any,
    questions: dict[str, dict[str, Any]],
    model: str = "jev-latest",
    timeout: float = 30.0,
    retries: int = 3,
) -> dict[str, Any]:
    """调用 JEV /api/v1/decide 接口并返回解析后的响应字典。"""
    key, url = load_jev_config()
    cli = _get_httpx_client(timeout=timeout)
    payload: dict[str, Any] = {
        "model": model,
        "state": state,
        "questions": questions,
    }
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            resp = cli.post(url, headers=headers, json=payload, timeout=timeout)
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                wait = (5.0 + attempt * 5.0) if resp.status_code == 429 else min(15.0, 1.8 ** attempt)
                time.sleep(wait)
                continue
            raise RuntimeError(f"JEV HTTP {resp.status_code}: {resp.text[:500]}")
        except RuntimeError:
            raise
        except Exception as e:  # noqa: BLE001
            last_err = e
            if attempt < retries - 1:
                time.sleep(min(15.0, 1.8 ** attempt))
                continue
            raise RuntimeError(f"JEV 请求失败: {e}") from e
    raise RuntimeError(f"JEV 重试耗尽: {last_err}")


def _extract_noul_prob(item: Any) -> float | None:
    """从单个 question 响应中尽力提取概率值。"""
    if isinstance(item, (int, float)):
        return float(item)
    if isinstance(item, dict):
        for k in ("noul", "probability", "prob", "score", "confidence", "value"):
            v = item.get(k)
            if isinstance(v, (int, float)):
                return float(v)
            if isinstance(v, bool):
                return 1.0 if v else 0.0
    return None


def score_chunks_for_pruning(
    query: str,
    chunks: list[str],
    model: str = "jev-latest",
) -> list[dict[str, Any]]:
    """对候选文本块逐块调用 JEV，判断是否包含核心步骤或前置/导语信息。"""
    questions = {
        "keep_step": {
            "type": "noul",
            "instructions": (
                "Does this chunk contain core steps or direct facts "
                "needed to answer the query?"
            ),
        },
        "keep_prereq": {
            "type": "noul",
            "instructions": (
                "Does this chunk contain essential prerequisites, intro context, "
                "or warnings required before following the steps?"
            ),
        },
    }
    results: list[dict[str, Any]] = []
    for idx, chunk in enumerate(chunks):
        raw = jev_decide(
            state={"query": query, "chunk": chunk},
            questions=questions,
            model=model,
        )
        answers = raw.get("answers") or raw.get("results") or raw
        keep_step = _extract_noul_prob(answers.get("keep_step")) if isinstance(answers, dict) else None
        keep_prereq = _extract_noul_prob(answers.get("keep_prereq")) if isinstance(answers, dict) else None
        results.append(
            {
                "index": idx,
                "keep_step": keep_step,
                "keep_prereq": keep_prereq,
                "raw": raw,
            }
        )
    return results


if __name__ == "__main__":
    sample_state = {
        "query": "How do I disconnect a payment provider in Wix?",
        "chunk": (
            "[Disconnecting a Payment Provider > To disconnect a payment provider:] "
            "1. Go to Accept Payments in your site's dashboard. "
            "2. Click Manage next to the relevant payment provider. "
            "3. Click Disconnect."
        ),
    }
    sample_questions = {
        "keep_step": {
            "type": "noul",
            "instructions": (
                "Does this chunk contain core steps or direct facts "
                "needed to answer the query?"
            ),
        },
        "keep_prereq": {
            "type": "noul",
            "instructions": (
                "Does this chunk contain essential prerequisites, intro context, "
                "or warnings required before following the steps?"
            ),
        },
    }
    resp_json = jev_decide(sample_state, sample_questions)
    print(json.dumps(resp_json, ensure_ascii=False, indent=2))
