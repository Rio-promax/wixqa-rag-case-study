# B1：0056 / 0181 两轮完整输入差异

## expertwritten-0056 — I would like to know how many sites I can have.

| 项 | R38-B | R39 |
|---|---|---|
| prompt_chars（= sum len(contexts[].text)） | 11945 | 12415 |
| 文档数 | 10 | 10 |
| 目录在 Doc1 | True | True |
| `...` 区间分隔符总数 | 0 | 0 |
| 模型 / 评委 / judge_samples | gpt-6.1-sol / gpt-6.1-sol / 3 | gpt-6.1-sol / gpt-6.1-sol / 3 |
| prompt_mode / max_tokens / thinking（记录值） | deep_v2_struct / 1500 / auto | deep_v2_struct / 1500 / off |

### 排序与逐篇正文

| 排名 | R38-B article_id / 标题 / 正文字数 | R39 article_id / 标题 / 正文字数 | 正文逐字相同 |
|---:|---|---|---|
| 1 | 9f7c7578 / Request: Creating Multiple Test Sites / 250c | 9f7c7578 / Request: Creating Multiple Test Sites / 250c | 是 |
| 2 | 980e5414 / Revamping Your Site / 1238c | 980e5414 / Revamping Your Site / 1238c | 是 |
| 3 | 78dc0abf / Managing Multiple Sites Under One Account / 3326c | 78dc0abf / Managing Multiple Sites Under One Account / 3796c | 否 |
| 4 | 2b74df85 / Purchasing Multiple Site Plans Under One Wix / 825c | 709e8ac9 / Wix Studio FAQs: Using the Workspace / 1345c | 否 |
| 5 | 709e8ac9 / Wix Studio FAQs: Using the Workspace / 1345c | 2b74df85 / Purchasing Multiple Site Plans Under One Wix / 825c | 否 |
| 6 | e5be182b / Wix Studio App: Creating and Editing Your Wo / 934c | e5be182b / Wix Studio App: Creating and Editing Your Wo / 934c | 是 |
| 7 | 50e55dbc / Request: Adding Multiple Hotels to Your Site / 523c | 50e55dbc / Request: Adding Multiple Hotels to Your Site / 523c | 是 |
| 8 | c8ecc53e / Switching Your Site Template / 472c | 99e60cdf / Building a Website for Free / 368c | 否 |
| 9 | 99e60cdf / Building a Website for Free / 368c | c8ecc53e / Switching Your Site Template / 472c | 否 |
| 10 | edd57367 / Creating More than One Wix Account / 1597c | edd57367 / Creating More than One Wix Account / 1597c | 是 |

### 文档边界与重排

- R38-B 顺序: 9f7c7578 → 980e5414 → 78dc0abf → 2b74df85 → 709e8ac9 → e5be182b → 50e55dbc → c8ecc53e → 99e60cdf → edd57367
- R39 顺序:    9f7c7578 → 980e5414 → 78dc0abf → 709e8ac9 → 2b74df85 → e5be182b → 50e55dbc → 99e60cdf → c8ecc53e → edd57367
- 变动文档 4 篇: [('709e8ac9', 5, 4), ('2b74df85', 4, 5), ('99e60cdf', 9, 8), ('c8ecc53e', 8, 9)]
- 两轮均使用 `=== Candidate Documents ===` 目录 + `[Doc i] ... [/Doc i]` 包裹；目录与边界不占 20,000 正文预算。

### 逐篇正文变化（截断/扩展）

- Doc 3→3 78dc0abf 3326c → 3796c；`...` 0→0

## expertwritten-0181 — Im having trouble with my URL not indexing on Google. The URL inspection says the URL is available to Google and can be indexed, but its still not indexing.

| 项 | R38-B | R39 |
|---|---|---|
| prompt_chars（= sum len(contexts[].text)） | 13927 | 13927 |
| 文档数 | 10 | 10 |
| 目录在 Doc1 | True | True |
| `...` 区间分隔符总数 | 0 | 0 |
| 模型 / 评委 / judge_samples | gpt-6.1-sol / gpt-6.1-sol / 3 | gpt-6.1-sol / gpt-6.1-sol / 3 |
| prompt_mode / max_tokens / thinking（记录值） | deep_v2_struct / 1500 / auto | deep_v2_struct / 1500 / off |

### 排序与逐篇正文

| 排名 | R38-B article_id / 标题 / 正文字数 | R39 article_id / 标题 / 正文字数 | 正文逐字相同 |
|---:|---|---|---|
| 1 | 457cea59 / Google Search Console: Discovered - Currentl / 1112c | 457cea59 / Google Search Console: Discovered - Currentl / 1112c | 是 |
| 2 | 60e1dec5 / Google Search Console: Crawled - Currently N / 820c | 60e1dec5 / Google Search Console: Crawled - Currently N / 820c | 是 |
| 3 | c4e0833c / Google Search Console: Using the URL Inspect / 2509c | c4e0833c / Google Search Console: Using the URL Inspect / 2509c | 是 |
| 4 | 97335afa / Google Search Console: Submitted URL Marked  / 1789c | 97335afa / Google Search Console: Submitted URL Marked  / 1789c | 是 |
| 5 | 59be6e01 / Wix Site Inspection: Understanding Your Site / 1304c | 59be6e01 / Wix Site Inspection: Understanding Your Site / 1304c | 是 |
| 6 | 56814096 / Site or Pages Not Appearing in Search Engine / 924c | 56814096 / Site or Pages Not Appearing in Search Engine / 924c | 是 |
| 7 | 2a73ce56 / Wix Editor: Publishing Your Site / 807c | 0ffa70ce / Wix Site Inspection: An Overview / 965c | 否 |
| 8 | c0f1c23e / Checking If Your Site is Indexed by Search E / 1405c | 2a73ce56 / Wix Editor: Publishing Your Site / 807c | 否 |
| 9 | 0ffa70ce / Wix Site Inspection: An Overview / 965c | c0f1c23e / Checking If Your Site is Indexed by Search E / 1405c | 否 |
| 10 | 37cb4303 / Verifying Your Site with Google Search Conso / 983c | 37cb4303 / Verifying Your Site with Google Search Conso / 983c | 是 |

### 文档边界与重排

- R38-B 顺序: 457cea59 → 60e1dec5 → c4e0833c → 97335afa → 59be6e01 → 56814096 → 2a73ce56 → c0f1c23e → 0ffa70ce → 37cb4303
- R39 顺序:    457cea59 → 60e1dec5 → c4e0833c → 97335afa → 59be6e01 → 56814096 → 0ffa70ce → 2a73ce56 → c0f1c23e → 37cb4303
- 变动文档 3 篇: [('0ffa70ce', 9, 7), ('2a73ce56', 7, 8), ('c0f1c23e', 8, 9)]
- 两轮均使用 `=== Candidate Documents ===` 目录 + `[Doc i] ... [/Doc i]` 包裹；目录与边界不占 20,000 正文预算。

### 逐篇正文变化（截断/扩展）


