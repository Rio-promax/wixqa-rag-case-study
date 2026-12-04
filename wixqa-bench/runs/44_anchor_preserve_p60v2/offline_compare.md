# v4.7 vs seed-preserving candidate: actual context audit

Read-only offline comparison of `data/cache/ctx_v4_7_compact_struct_p60v2.jsonl` and this run's `candidate.jsonl`.
No model, retrieval, re-ranking, or gold-guided in-article selection was used.

- Questions: 60; exact qid/order match with `probe60_v2`: **True**.
- Retrieved article IDs and order: unchanged on all questions: **True**.
- Overview strings: unchanged: **True**; inherited from v4.7 (`OVERVIEW_PENALTY=0.03`).
- Original body text retained verbatim as each candidate body's prefix: **True**.
- Every added segment matches a complete source sentence/segment in the same KB article: **True**.
- Added body segments: 20 across 6 document bodies / 6 questions.
- Body budget: maximum **19,998 / 20,000**; over-budget questions **0**.
- Total context budget: maximum **21,473 / 22,000**; over-budget questions **0**.

## Three requested evidence checks

| qid | Refusal status labels in Doc 1 (7) / all contexts | Customer Care in Doc 1 | Full Read/Read & Write sentence | Assessment |
|---|---:|---|---|---|
| 0031 | 0/7; 0/7 | — | — | FAIL |
| 0023 | — | 保留 | — | PASS |
| 0180 | — | — | 保留 | PASS |

0031 status labels checked: `Expires in`, `Expired`, `Final`, `Accepted`, `Disputed`, `Lost`, `Won`.
The 0031 Doc 1 article is type `overview`; `Expires in` first occurs at KB body offset 7,005.
0031 Doc 1 seed is 3,408 chars; its candidate is 3,789 chars. The v4.7 overview soft cap is 3,800 chars per overview article. The whole question's body grows 15,469→15,850, leaving 4,150 aggregate body chars, but the fixed per-overview cap blocks contiguous expansion from the seed to the status section.

## Changed questions and appended segments

### expertwritten-0031 — body 15,850 chars; total context 16,244 → 16,625
- Doc 1: appended 3 complete segment(s):
  - `For example, your customer can claim that the terms of sale were misrepresented if you charged them for the correct amount, but in a different currency.`
  - `Your customer claims they've cancelled the purchaseYour customer claims that you didn't refund them for products they've already returned or cancelled.`
  - `Accepting the chargeback means that the funds remain with your customer.`
### expertwritten-0056 — body 11,342 chars; total context 11,954 → 12,418
- Doc 3: appended 6 complete segment(s):
  - `Edit the Site name and click Duplicate.`
  - `Freelancers and designersIf you are an agency or freelancer that designs sites for clients you can join the Wix Partner program where you'll have access to exclusive features and benefits.`
  - `Learn more about the Wix Partner Program.`
  - `FAQsClick a question below to learn more about managing multiple sites under one account.`
  - `Can I assign a Premium plan to a different site in my account?`
  - `Click Assign to a Different Site.`
### expertwritten-0078 — body 19,952 chars; total context 21,174 → 21,336
- Doc 3: appended 2 complete segment(s):
  - `Pages containing no content at all may be removed from Google's index entirely.`
  - `To avoid this issue, we recommend including at least 250-400 words on the page.`
### expertwritten-0112 — body 14,934 chars; total context 15,879 → 16,129
- Doc 2: appended 3 complete segment(s):
  - `If the paused campaign was your last active campaign on the account, auto renew is turned off for the subscription.`
  - `Note: Any Google Ads credits that have an expiry date may expire while the campaign is paused.`
  - `Ad credit is saved in your account.`
### expertwritten-0183 — body 19,981 chars; total context 21,044 → 21,253
- Doc 1: appended 4 complete segment(s):
  - `You will connect and fully customize the table later.`
  - `Wix EditorStudio Editor
Go to your editor.`
  - `Click Add Elements  on the left side of the editor.`
  - `Click and drag the table you want to use onto the page.`
### expertwritten-0193 — body 16,735 chars; total context 17,982 → 18,157
- Doc 1: appended 2 complete segment(s):
  - `A manual action prevents your page from appearing in Google search results.`
  - `You can use Google Search Console to check if Google has applied any manual actions to the page.`

## Deletion, splice, and budget scan

- Body deletions: **0**; the test is exact prefix retention for every selected document.
- Incomplete or non-KB appended segments: **0**.
- Article order/overview/budget failures: **0 total errors**.
