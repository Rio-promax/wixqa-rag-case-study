# -*- coding: utf-8 -*-
"""探测 bge 免费档是否仍在、是否真的免费。

只看两件事：
1. 模型列表里 BAAI/bge-m3 与 Pro/BAAI/bge-m3 是否都还在，字段里有没有价格信息
2. 实际调用免费档，看返回头（限流/计费提示）与响应体
"""

import json
import os
import pathlib
import urllib.error
import urllib.request

BASE = "https://api.siliconflow.cn/v1"


def load_env(path=".env"):
    p = pathlib.Path(path)
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def raw(path, payload=None):
    """返回 (status, headers, body_text)"""
    key = os.environ.get("SILICONFLOW_API_KEY", "")
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + path, data=data, headers=headers,
                                 method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read().decode("utf-8", "replace")
    except urllib.error.URLError as e:
        return -1, {}, f"网络不可达: {e.reason}"


def show_headers(h):
    keys = [k for k in h if any(t in k.lower() for t in
            ("ratelimit", "rate-limit", "retry", "x-", "limit", "remain", "balance"))]
    for k in keys:
        print(f"      {k}: {h[k]}")
    if not keys:
        print("      (无相关响应头)")


def main():
    load_env()
    print("=" * 60)
    print("A. embedding 模型列表里的 bge 全部条目")
    st, _, body = raw("/models?sub_type=embedding")
    print(f"   HTTP {st}")
    if st == 200:
        data = json.loads(body).get("data", [])
        bge = [m for m in data if "bge" in m.get("id", "").lower()]
        print(f"   共 {len(data)} 个 embedding 模型，其中 bge 系 {len(bge)} 个：")
        for m in bge:
            print(f"   - id={m.get('id')}")
            extra = {k: v for k, v in m.items() if k not in ("id", "object", "created")}
            if extra:
                print(f"      其他字段: {json.dumps(extra, ensure_ascii=False)[:300]}")
    else:
        print(body[:400])

    print("=" * 60)
    print("B. rerank 类模型列表")
    st, _, body = raw("/models?sub_type=reranker")
    print(f"   HTTP {st}")
    if st == 200:
        for m in json.loads(body).get("data", []):
            print(f"   - {m.get('id')}")
    else:
        print(body[:400])

    print("=" * 60)
    print("C. 免费档 bge-m3 实调（看响应头有无计费/限流信号）")
    st, h, body = raw("/embeddings", {"model": "BAAI/bge-m3", "input": ["测试"]})
    print(f"   HTTP {st}")
    print(f"   body: {body[:200]}")
    show_headers(h)

    print("=" * 60)
    print("D. Pro/BAAI/bge-m3 实调（付费档，无余额时看报错措辞）")
    st, h, body = raw("/embeddings", {"model": "Pro/BAAI/bge-m3", "input": ["测试"]})
    print(f"   HTTP {st}")
    print(f"   body: {body[:300]}")
    show_headers(h)

    print("=" * 60)
    print("E. 免费 reranker 实调")
    st, h, body = raw("/rerank", {"model": "BAAI/bge-reranker-v2-m3",
                                  "query": "退货", "documents": ["退货流程", "营业时间"]})
    print(f"   HTTP {st}")
    print(f"   body: {body[:200]}")
    show_headers(h)


if __name__ == "__main__":
    main()
