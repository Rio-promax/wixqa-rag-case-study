# -*- coding: utf-8 -*-
"""硅基流动接入自检：模型列表 / 向量化 / 重排。

只依赖标准库，无需 pip install。
用法：python test_siliconflow.py
"""

import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1")

EMBED_MODEL = "BAAI/bge-m3"
RERANK_MODEL = "BAAI/bge-reranker-v2-m3"


def load_env(path=".env"):
    p = pathlib.Path(path)
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def mask(secret):
    if not secret:
        return "(empty)"
    return f"{secret[:6]}...{secret[-4:]} (len={len(secret)})"


def call(path, payload=None):
    api_key = os.environ.get("SILICONFLOW_API_KEY", "")
    if not api_key:
        sys.exit("FAIL: 缺少 SILICONFLOW_API_KEY，请检查 .env")

    url = BASE + path
    headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(
        url, data=data, headers=headers, method="POST" if data else "GET"
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:600]
        sys.exit(f"FAIL: HTTP {exc.code} <- {url}\n{body}")
    except urllib.error.URLError as exc:
        sys.exit(f"FAIL: 网络不可达 <- {url}\n{exc.reason}")


def check_models():
    print("[1/3] 拉取模型列表 ...", end=" ", flush=True)
    payload = call("/models?sub_type=embedding")
    ids = [m.get("id", "") for m in payload.get("data", [])]
    hit = [i for i in ids if "bge" in i.lower() or "rerank" in i.lower() or "qwen3-emb" in i.lower()]
    print(f"OK  embedding 类 {len(ids)} 个")
    for i in hit[:12]:
        print(f"      - {i}")
    if EMBED_MODEL not in ids:
        print(f"      note: 列表中未见 {EMBED_MODEL}，后面仍会直接试调")


def check_embedding():
    print("[2/3] 向量化 bge-m3 ...", end=" ", flush=True)
    texts = ["退货需在收货后七天内申请", "我们的门店营业时间是早九点到晚九点"]
    payload = call("/embeddings", {"model": EMBED_MODEL, "input": texts})
    vectors = [d["embedding"] for d in payload.get("data", [])]
    if not vectors:
        sys.exit("FAIL: 返回中没有 embedding 字段")

    dim = len(vectors[0])
    usage = payload.get("usage", {})
    print(f"OK  {len(vectors)} 条，维度 {dim}，tokens {usage.get('total_tokens', '?')}")
    if dim != 1024:
        print(f"      note: bge-m3 预期 1024 维，实际 {dim}")

    dot = sum(a * b for a, b in zip(vectors[0], vectors[1]))
    norm = (sum(a * a for a in vectors[0]) ** 0.5) * (sum(b * b for b in vectors[1]) ** 0.5)
    print(f"      两条文本余弦相似度 = {dot / norm:.4f}")


def check_rerank():
    print("[3/3] 重排 bge-reranker-v2-m3 ...", end=" ", flush=True)
    query = "如何申请退货"
    documents = [
        "退货需在收货后七天内申请，超期不予受理。",
        "我们的门店营业时间为早九点到晚九点。",
        "申请退货请登录订单页面，点击申请售后并填写原因。",
    ]
    payload = call(
        "/rerank",
        {
            "model": RERANK_MODEL,
            "query": query,
            "documents": documents,
            "top_n": 3,
            "return_documents": False,
        },
    )
    results = payload.get("results", [])
    if not results:
        sys.exit("FAIL: 返回中没有 results")

    print(f"OK  返回 {len(results)} 条排序")
    for rank, item in enumerate(results, 1):
        idx = item.get("index")
        score = item.get("relevance_score", 0.0)
        print(f"      #{rank} 原文第{idx + 1}条  score={score:.4f}")


def main():
    load_env()
    print(f"base_url = {BASE}")
    print(f"api_key  = {mask(os.environ.get('SILICONFLOW_API_KEY'))}")
    print("-" * 52)
    check_models()
    check_embedding()
    check_rerank()
    print("-" * 52)
    print("全部通过：向量 + 重排链路可用")


if __name__ == "__main__":
    main()
