# 31 · v4.3 + JEV（probe60 端到端）

- **日期**：2026-11-27
- **等级**：L1（probe60 固定 60 题）
- **状态**：离线关卡**已通过**，端到端评测进行中（结果待从 jsonl 现算填入）。

## 冻结条件（待执行）

| 项 | 计划值 |
|---|---|
| 题集 | `runs/index/probe60.jsonl`（60 题） |
| 基线配置 | R30 胜出配置：`--prompt-mode deep` |
| 作答 | `qwen3.7-flash`（百炼，思考关闭，`max_tokens=800`） |
| 评委 | `<wanAPI gpt-6.1-sol>`，F×3 / G×1 / CR×1 |
| 上下文 | 待 `build_v4_ctx.py --v43 --use-jev` 生成，输出 `data/cache/ctx_v4_3_jev_p60.jsonl` |
| 离线关卡 | all_hit ≥ 51/60 且 41 道高分题（`r0_f ≥ 0.7`）零掉榜；通过后才跑端到端 |
| 输出 | `runs/31_v4_3_jev_p60/...jsonl`（尚未产生） |

## JEV 连接恢复（2026-11-27 11:16–11:33）

- 初 blockage：`jevtypesafeai.com` 在当前环境 DNS `getaddrinfo failed`（`tmp/build_v4_jev.log`）。用户从 JEV Usage 后台确认服务与 key 有效（3 次 OK 调用），并提供两个公网 IP：`104.21.9.222` / `172.67.161.91`。
- 方案：不改任何源码文件，用临时 runner `tmp/run_v43_jev.py` 在进程内 patch `socket.getaddrinfo`，把 `jevtypesafeai.com` 映射到 `104.21.9.222`；`jev_client.py`、`build_v4_ctx.py`、judge prompt、`agent.py` 全部原样。TLS/Host/SNI 保持为原域名，证书校验未降级。
- 探测：IP 直连 + 正确 Host/SNI → HTTP 200；`jev-latest` → `jev-1.14.0`，noul=0.94，key 认证通过，额度 $4.999。
- 构建：`tmp/run_v43_jev_r4.log`，耗时 8.5 min；产物 `data/cache/ctx_v4_3_jev_p60.jsonl` + `v4_3_jev_metrics_p60.json`（新路径，未覆盖既有无 JEV 上下文）。
- 构建中一次 pickle `__main__` 报错（runner 直接 import 方式）已改用 `runpy` 原样执行解决；一次构建被用户中断（r3），重跑 r4 成功。

## 离线关卡（从 ctx jsonl 现算）

| 指标 | JEV ctx | R29/R30 基线 ctx |
|---|---:|---:|
| all_hit | **51/60** | 51/60 |
| 高分题（`r0_f ≥ 0.7`） | 41 题，命中 37 | 41 题，命中 37 |
| 高分题相对基线掉榜 | **0** | — |
| 全量相对基线掉榜 | **0** | — |
| 平均字符 | 7,705 | 8,078 |

- 判定：**通过**（all_hit=51 达标、41 道高分题零新增掉榜）；4 道高分题未命中是基线本就缺的，JEV 未造成新增。

## 结果（从 `jev_deep_p60_sol.jsonl` 现算）

- 质检：60/60，err=0，缺评=0，truncated **4**（0034/0098/0107/0176），prompt_mode 全为 deep；all_hit 51/60。
- 指标：F **0.7317** / G 0.8615 / CR 0.7792 / 平均 7,705 字符 / 2,328 token / 8,236ms。
- 对 R30（deep，无 JEV）：ΔF **−0.0169**，90% CI **[−0.0510,+0.0132] 跨 0** → **无差异**（涨 18 / 跌 23 / 平 19）。逐题表 `paired_vs_R30.md`。
- 额外耗时与费用：JEV 上下文构建 **8.5 分钟**（probe60）；JEV API 单次调用约 $0.00013，构建期总成本极小（额度从 $5.000000 降至约 $4.999）。端到端作答+评委参考成本约 ¥0.43/60 题（R30 约 ¥0.72，但两者 `judge_usage` 记账口径不同，不可直接相减）。
- **判定**：JEV 剪枝未带来 F 提升（点估计反而 −0.017，CI 跨 0），且截断从 3 增至 4；**R30（v4.3 ctx + deep Prompt，无 JEV）仍为胜出配置**。R31 不进 R32。

> 按用户协议，R32（140 题留出集）需用户明确确认最终胜出配置后才执行。
