# -*- coding: utf-8 -*-
"""免费档 bge-m3 实测：并发能力 + 是否有 429 / 计费信号。

16 并发，每个请求 8 条短文本，共 128 条。不写入任何数据，只读测试。
"""

import json
import os
import pathlib
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = "https://api.siliconflow.cn/v1"
N_REQ = 16
BATCH = 8
TEXT = "退货需在收货后七天内申请，逾期不予受理。请在订单页面提交售后工单。"

for line in pathlib.Path(".env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
KEY = os.environ["SILICONFLOW_API_KEY"]


def one(i, model):
    payload = {"model": model, "input": [f"{TEXT}({i}-{j})" for j in range(BATCH)]}
    req = urllib.request.Request(
        BASE + "/embeddings",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            body = json.loads(r.read().decode())
            return r.status, time.time() - t0, len(body.get("data", [])), None
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "replace")
        return e.code, time.time() - t0, 0, txt[:200]
    except Exception as e:
        return -1, time.time() - t0, 0, f"{type(e).__name__}: {e}"


def run(model, label):
    print(f"\n=== {label}：{model} ===")
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=N_REQ) as ex:
        res = list(ex.map(lambda i: one(i, model), range(N_REQ)))
    total = time.time() - t0
    ok = [r for r in res if r[0] == 200]
    bad = [r for r in res if r[0] != 200]
    lat = sorted(r[1] for r in res)
    print(f"  成功 {len(ok)}/{N_REQ}  总耗时 {total:.2f}s")
    print(f"  延迟 中位 {lat[len(lat)//2]:.2f}s  P90 {lat[int(len(lat)*0.9)-1]:.2f}s  最大 {lat[-1]:.2f}s")
    if bad:
        codes = {}
        for r in bad:
            codes.setdefault(r[0], []).append(r[3])
        for code, msgs in codes.items():
            print(f"  失败 HTTP {code} ×{len(msgs)}  例: {msgs[0]}")
    else:
        print("  无 429 / 无报错")
    return len(ok), total


if __name__ == "__main__":
    print(f"并发 {N_REQ}，每请求 {BATCH} 条文本（共 {N_REQ * BATCH} 条）")
    run("BAAI/bge-m3", "免费档")
    run("Pro/BAAI/bge-m3", "付费档对照")
