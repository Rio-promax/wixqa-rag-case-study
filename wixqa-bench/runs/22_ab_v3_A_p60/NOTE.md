# 22 · v3 方案 A 端到端 60 题（换尺子试跑，已作废）

- **日期**：2026-11-26
- **等级**：L1（probe60），**但尺子与历史不一致，不构成受控对照**
- **产物**：`ab_v3_A_p60.jsonl`（60 题作答完整，**评审仅 28/60**）、`run.log`
- **状态**：**作废，被 `runs/24_ab_v3_A_p60/` 取代**

## 为什么作废

当天百炼 `dashscope.aliyuncs.com` 从本执行环境（AWS ap-northeast-1）不可达：4 个服务 IP 的 TLS 全被中断，Google / Cloudflare 两套独立 DNS 给出同一组 IP，直连、走 7897、走 11980、`--resolve` 均失败；国际站 `dashscope-intl` 可握手但 key 被判 `invalid_api_key`。为不阻塞 Phase 3，改用 SiliconFlow：

- 作答 `Qwen/Qwen3.8-27B`、评委 `deepseek-ai/DeepSeek-V4-Pro`
- **与历史（qwen3.7-flash / qwen3.8-flash）不是同一把尺子**，F/CR/G 不可与 0.794 比较

跑到评审第 28 题时 SiliconFlow 余额耗尽（402 `account balance is insufficient`），剩余 32 题评审全部落空，**F 只是在 28 题上的均值**（0.841），不能当 60 题结果。

## 仍然有效的读数

检索侧三项**不依赖尺子**，且与 21 轮离线逐位一致，可作链路验证：

| 指标 | 22（SiliconFlow 尺子） | 21 离线 | 24（百炼尺子） |
|---|---:|---:|---:|
| retrieval_hit | 0.7333 | 0.7333 | 0.7333 |
| retrieval_recall | 0.7972 | 0.7972 | 0.7972 |
| 平均 prompt 字符 | 8,425.9 | 8,425.9 | 8,425.9 |

**结论**：`--ctx-file` 注入链路在这三次里完全一致，上下文没丢没改。

## 教训

1. 先用 3 题冒烟确认端点稳定与余额，再放 60 题；不要并行起两个 60 题任务抢同一份余额。
2. **尺子不齐的 run 不要留在编号序列里当"结果"**。本目录只作试跑记录，任何结论以 24/25 为准。
