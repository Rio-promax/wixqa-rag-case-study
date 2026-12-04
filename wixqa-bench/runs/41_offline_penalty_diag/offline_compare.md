# 离线上下文对照：v4.7 / v4.8 / v4.9 组合候选

- 数据源：三份实际构建的 ctx jsonl；`v4.9cand` = v4.8 锚点装配 + `OVERVIEW_PENALTY=0.03`。
- 本文件只回答「模型能看到什么」；不含任何新作答或评委结果。
- 候选构建日志：`build_ctx_v49.log`；脚本差异：`candidate_builder.diff`。

## 0. 预算硬校验（从实际 items/text 现算）

| 版本 | avg body | max body | avg effective | max effective | >20K body | >22K effective |
|---|---:|---:|---:|---:|---:|---:|
| v4.7 | 16,938.3 | 19,998 | 18,169.0 | 21,473 | 0 | 0 |
| v4.8 | 16,886.8 | 20,000 | 18,117.4 | 21,476 | 0 | 0 |
| v4.9cand | 16,951.6 | 20,000 | 18,182.2 | 21,476 | 0 | 0 |

## 1. 三道定向题

### expertwritten-0031 — I need to track the status of chargeback #1124381935-1.

| 版本 | 锚点文档排名/字符 | Expires in | Expired | Final | Accepted | Lost | Disputed | Action needed | Won |
|---|---|---|---|---|---|---|---|---|---|
| v4.7 | rank 1 / 3408c | — | — | — | — | ✓7 | ✓2,3,6 | ✓2 | ✓2,3 |
| v4.8 | rank 1 / 3719c | ✓1,2 | ✓1,2 | ✓1,2 | ✓1,2 | ✓1,2,7 | ✓1,2,3,6 | ✓1,2 | ✓1,2,3 |
| v4.9cand | rank 1 / 3719c | ✓1,2 | ✓1,2 | ✓1,2 | ✓1,2 | ✓1,2,7 | ✓1,2,3,6 | ✓1,2 | ✓1,2,3 |

- `v4.7` / `Lost` / Doc 7 (b9252e3b, 2156c): liable for fees incurred as a result of the chargeback. Learn more in our Terms of Use. Any data that relies on purchased features could be lost.Important:Before filing a dispute with your bank or credit card company, always contact Wix Customer Care with any questions concerning a charge from Wix.Chargebacks for Premium plan paymentsIf you perform a chargeback for a payment made f
- `v4.7` / `Disputed` / Doc 2 (2d70240c, 3631c): ing: Funds coming into your account for a sale. Refund: Funds leaving your account due to a sale being refunded. Chargeback: A customer has disputed your charge with his card provider or bank. The funds have been returned to the customer's account. Note: Chargebacks are decided by the credit card provider / bank, and not by Wix. Funds Transfer: If your account has a negative balance, W
- `v4.7` / `Disputed` / Doc 3 (168d1be8, 2422c): r payout. Declined: The transaction has been declined. Refunded: The payment has been refunded to your customer. Chargeback: A customer has disputed your charge with his card provider or bank. The funds have been returned to the customer's account. Learn more about chargebacksNote: Only active statuses appear in the payments list; e.g. if you didn't receive a Chargeback, you won’t see
- `v4.7` / `Disputed` / Doc 6 (90c0f190, 754c): demand made by a credit card or BNPL provider for a merchant to return funds to a customer when they report a transaction as fraudulent or disputed. Unlike a regular refund request, where it's just between you and your customer, a chargeback also involves banks and payment networks (e.g. Visa, Mastercard, Affirm, etc.). Any chargeback requires an investment of time and resources from
- `v4.7` / `Action needed` / Doc 2 (2d70240c, 3631c): r to chargeback a payment, and the request is sent by the bank to Wix Payments, the payment appears in the payments dashboard in Status as: Action Needed. Once the funds are settled to the card issuer, the status of the payment changes to Chargeback. Should the merchant (you) dispute a chargeback and the bank accepts the dispute, the payment appears in the payments dashboard in Status as: C
- `v4.7` / `Won` / Doc 2 (2d70240c, 3631c): hboard in Status as: Chargeback In Dispute. Once the card issuer pays the funds back to Wix the status of the payment changes to Chargeback Won, which means the chargeback was reversed.Payment Table FieldsThe table has the following fields: Order Date: The date in which the order was placed. Customer: The name of the customer who placed the order. Product/Service: A description o
- `v4.7` / `Won` / Doc 3 (168d1be8, 2422c): s account. Learn more about chargebacksNote: Only active statuses appear in the payments list; e.g. if you didn't receive a Chargeback, you won’t see it in the filter options. Manual (Offline) PaymentsIf you're receiving payments using the manual (offline) method, they will only appear in the payments list if you mark them as paid.See how to mark manual payments as paid: Store ord
- `v4.8` / `Expires in` / Doc 1 (a4bf9c1c, 3719c): ded: You received a chargeback and can choose whether to accept it or dispute it. You're still within the timeframe to submit the dispute. Expires in "X" days: You received a chargeback and can choose whether to accept it or dispute it. You have the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now fin
- `v4.8` / `Expires in` / Doc 2 (2d70240c, 3785c): ded: You received a chargeback and can choose whether to accept it or dispute it. You're still within the timeframe to submit the dispute. Expires in "X" days: You received a chargeback and can choose whether to accept it or dispute it. You have the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now fin
- `v4.8` / `Expired` / Doc 1 (a4bf9c1c, 3719c): : You received a chargeback and can choose whether to accept it or dispute it. You have the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and a
- `v4.8` / `Expired` / Doc 2 (2d70240c, 3785c): : You received a chargeback and can choose whether to accept it or dispute it. You have the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and a
- `v4.8` / `Final` / Doc 1 (a4bf9c1c, 3719c): e to dispute a chargebackUnder the chargeback reason you can see the deadline for filing a dispute. After this date, the chargeback becomes final and you will no longer have the option to dispute. Below are the different timeframes for disputing a chargeback and receiving a resolution. Wix Payments and its payment processors (Adyen/Stripe) define these timeframes, which means they m
- `v4.8` / `Final` / Doc 2 (2d70240c, 3785c): the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and accepted the claim. The funds remain with your customer. Disputed: You received a ch
- `v4.8` / `Accepted` / Doc 1 (a4bf9c1c, 3719c): eback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and accepted the claim. The funds remain with your customer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant card or BNPL provider. Lost: The card or BN
- `v4.8` / `Accepted` / Doc 2 (2d70240c, 3785c): eback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and accepted the claim. The funds remain with your customer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant credit card issuer. Lost: The bank and the
- `v4.8` / `Lost` / Doc 1 (a4bf9c1c, 3719c): ustomer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant card or BNPL provider. Lost: The card or BNPL provider have reviewed your dispute and found your evidence insufficient to prove the charge is legitimate. The funds will remain with the customer, and you will not be able to dispute the decision through Wix Payments. W
- `v4.8` / `Lost` / Doc 2 (2d70240c, 3785c): r customer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant credit card issuer. Lost: The bank and the credit card issuer have reviewed your dispute and found your evidence insufficient to prove the charge is legitimate. The funds will remain with the customer, and you will not be able to dispute the decision through Wix P
- `v4.8` / `Lost` / Doc 7 (b9252e3b, 2156c): liable for fees incurred as a result of the chargeback. Learn more in our Terms of Use. Any data that relies on purchased features could be lost.Important:Before filing a dispute with your bank or credit card company, always contact Wix Customer Care with any questions concerning a charge from Wix.Chargebacks for Premium plan paymentsIf you perform a chargeback for a payment made f
- `v4.8` / `Disputed` / Doc 1 (a4bf9c1c, 3719c): ute it. This status cannot be changed. Accepted: You received a chargeback and accepted the claim. The funds remain with your customer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant card or BNPL provider. Lost: The card or BNPL provider have reviewed your dispute and found your evidence insufficient to prove the charge is l
- `v4.8` / `Disputed` / Doc 2 (2d70240c, 3785c): ing: Funds coming into your account for a sale. Refund: Funds leaving your account due to a sale being refunded. Chargeback: A customer has disputed your charge with his card provider or bank. The funds have been returned to the customer's account. Note: Chargebacks are decided by the credit card provider / bank, and not by Wix. Funds Transfer: If your account has a negative balance, W
- `v4.8` / `Disputed` / Doc 3 (168d1be8, 2422c): r payout. Declined: The transaction has been declined. Refunded: The payment has been refunded to your customer. Chargeback: A customer has disputed your charge with his card provider or bank. The funds have been returned to the customer's account. Learn more about chargebacksNote: Only active statuses appear in the payments list; e.g. if you didn't receive a Chargeback, you won’t see
- `v4.8` / `Disputed` / Doc 6 (90c0f190, 754c): demand made by a credit card or BNPL provider for a merchant to return funds to a customer when they report a transaction as fraudulent or disputed. Unlike a regular refund request, where it's just between you and your customer, a chargeback also involves banks and payment networks (e.g. Visa, Mastercard, Affirm, etc.). Any chargeback requires an investment of time and resources from
- `v4.8` / `Action needed` / Doc 1 (a4bf9c1c, 3719c): oard. Go to your Wix Payments dashboard and see the status next to the relevant payment. The possible chargeback statuses are listed below. Action needed: You received a chargeback and can choose whether to accept it or dispute it. You're still within the timeframe to submit the dispute. Expires in "X" days: You received a chargeback and can choose whether to accept it or dispute it. You h
- `v4.8` / `Action needed` / Doc 2 (2d70240c, 3785c): der has been made without the cardholder’s knowledge or permission. Consider refunding the payment and holding off on fulfilling the order. Action needed: You received a chargeback and can choose whether to accept it or dispute it. You're still within the timeframe to submit the dispute. Expires in "X" days: You received a chargeback and can choose whether to accept it or dispute it. You h
- `v4.8` / `Won` / Doc 1 (a4bf9c1c, 3719c): e the charge is legitimate. The funds will remain with the customer, and you will not be able to dispute the decision through Wix Payments. Won: The card or BNPL provider have reviewed your dispute and decided to recognize the payment as a legitimate charge. The funds will return to your Wix Payments account along with the chargeback fee.Note:﻿﻿The Payment ID visible in your payme
- `v4.8` / `Won` / Doc 2 (2d70240c, 3785c): e the charge is legitimate. The funds will remain with the customer, and you will not be able to dispute the decision through Wix Payments. Won: The bank and the credit card issuer have reviewed your dispute and decided to recognize the payment as a legitimate charge. The funds will return to your Wix Payments account along with the chargeback fee.Note:The Payment ID visible in yo
- `v4.8` / `Won` / Doc 3 (168d1be8, 2422c): s account. Learn more about chargebacksNote: Only active statuses appear in the payments list; e.g. if you didn't receive a Chargeback, you won’t see it in the filter options. Manual (Offline) PaymentsIf you're receiving payments using the manual (offline) method, they will only appear in the payments list if you mark them as paid.See how to mark manual payments as paid: Store ord
- `v4.9cand` / `Expires in` / Doc 1 (a4bf9c1c, 3719c): ded: You received a chargeback and can choose whether to accept it or dispute it. You're still within the timeframe to submit the dispute. Expires in "X" days: You received a chargeback and can choose whether to accept it or dispute it. You have the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now fin
- `v4.9cand` / `Expires in` / Doc 2 (2d70240c, 3785c): ded: You received a chargeback and can choose whether to accept it or dispute it. You're still within the timeframe to submit the dispute. Expires in "X" days: You received a chargeback and can choose whether to accept it or dispute it. You have the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now fin
- `v4.9cand` / `Expired` / Doc 1 (a4bf9c1c, 3719c): : You received a chargeback and can choose whether to accept it or dispute it. You have the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and a
- `v4.9cand` / `Expired` / Doc 2 (2d70240c, 3785c): : You received a chargeback and can choose whether to accept it or dispute it. You have the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and a
- `v4.9cand` / `Final` / Doc 1 (a4bf9c1c, 3719c): e to dispute a chargebackUnder the chargeback reason you can see the deadline for filing a dispute. After this date, the chargeback becomes final and you will no longer have the option to dispute. Below are the different timeframes for disputing a chargeback and receiving a resolution. Wix Payments and its payment processors (Adyen/Stripe) define these timeframes, which means they m
- `v4.9cand` / `Final` / Doc 2 (2d70240c, 3785c): the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and accepted the claim. The funds remain with your customer. Disputed: You received a ch
- `v4.9cand` / `Accepted` / Doc 1 (a4bf9c1c, 3719c): eback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and accepted the claim. The funds remain with your customer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant card or BNPL provider. Lost: The card or BN
- `v4.9cand` / `Accepted` / Doc 2 (2d70240c, 3785c): eback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and accepted the claim. The funds remain with your customer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant credit card issuer. Lost: The bank and the
- `v4.9cand` / `Lost` / Doc 1 (a4bf9c1c, 3719c): ustomer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant card or BNPL provider. Lost: The card or BNPL provider have reviewed your dispute and found your evidence insufficient to prove the charge is legitimate. The funds will remain with the customer, and you will not be able to dispute the decision through Wix Payments. W
- `v4.9cand` / `Lost` / Doc 2 (2d70240c, 3785c): r customer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant credit card issuer. Lost: The bank and the credit card issuer have reviewed your dispute and found your evidence insufficient to prove the charge is legitimate. The funds will remain with the customer, and you will not be able to dispute the decision through Wix P
- `v4.9cand` / `Lost` / Doc 7 (b9252e3b, 2156c): liable for fees incurred as a result of the chargeback. Learn more in our Terms of Use. Any data that relies on purchased features could be lost.Important:Before filing a dispute with your bank or credit card company, always contact Wix Customer Care with any questions concerning a charge from Wix.Chargebacks for Premium plan paymentsIf you perform a chargeback for a payment made f
- `v4.9cand` / `Disputed` / Doc 1 (a4bf9c1c, 3719c): ute it. This status cannot be changed. Accepted: You received a chargeback and accepted the claim. The funds remain with your customer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant card or BNPL provider. Lost: The card or BNPL provider have reviewed your dispute and found your evidence insufficient to prove the charge is l
- `v4.9cand` / `Disputed` / Doc 2 (2d70240c, 3785c): ing: Funds coming into your account for a sale. Refund: Funds leaving your account due to a sale being refunded. Chargeback: A customer has disputed your charge with his card provider or bank. The funds have been returned to the customer's account. Note: Chargebacks are decided by the credit card provider / bank, and not by Wix. Funds Transfer: If your account has a negative balance, W
- `v4.9cand` / `Disputed` / Doc 3 (168d1be8, 2422c): r payout. Declined: The transaction has been declined. Refunded: The payment has been refunded to your customer. Chargeback: A customer has disputed your charge with his card provider or bank. The funds have been returned to the customer's account. Learn more about chargebacksNote: Only active statuses appear in the payments list; e.g. if you didn't receive a Chargeback, you won’t see
- `v4.9cand` / `Disputed` / Doc 6 (90c0f190, 754c): demand made by a credit card or BNPL provider for a merchant to return funds to a customer when they report a transaction as fraudulent or disputed. Unlike a regular refund request, where it's just between you and your customer, a chargeback also involves banks and payment networks (e.g. Visa, Mastercard, Affirm, etc.). Any chargeback requires an investment of time and resources from
- `v4.9cand` / `Action needed` / Doc 1 (a4bf9c1c, 3719c): oard. Go to your Wix Payments dashboard and see the status next to the relevant payment. The possible chargeback statuses are listed below. Action needed: You received a chargeback and can choose whether to accept it or dispute it. You're still within the timeframe to submit the dispute. Expires in "X" days: You received a chargeback and can choose whether to accept it or dispute it. You h
- `v4.9cand` / `Action needed` / Doc 2 (2d70240c, 3785c): der has been made without the cardholder’s knowledge or permission. Consider refunding the payment and holding off on fulfilling the order. Action needed: You received a chargeback and can choose whether to accept it or dispute it. You're still within the timeframe to submit the dispute. Expires in "X" days: You received a chargeback and can choose whether to accept it or dispute it. You h
- `v4.9cand` / `Won` / Doc 1 (a4bf9c1c, 3719c): e the charge is legitimate. The funds will remain with the customer, and you will not be able to dispute the decision through Wix Payments. Won: The card or BNPL provider have reviewed your dispute and decided to recognize the payment as a legitimate charge. The funds will return to your Wix Payments account along with the chargeback fee.Note:﻿﻿The Payment ID visible in your payme
- `v4.9cand` / `Won` / Doc 2 (2d70240c, 3785c): e the charge is legitimate. The funds will remain with the customer, and you will not be able to dispute the decision through Wix Payments. Won: The bank and the credit card issuer have reviewed your dispute and decided to recognize the payment as a legitimate charge. The funds will return to your Wix Payments account along with the chargeback fee.Note:The Payment ID visible in yo
- `v4.9cand` / `Won` / Doc 3 (168d1be8, 2422c): s account. Learn more about chargebacksNote: Only active statuses appear in the payments list; e.g. if you didn't receive a Chargeback, you won’t see it in the filter options. Manual (Offline) PaymentsIf you're receiving payments using the manual (offline) method, they will only appear in the payments list if you mark them as paid.See how to mark manual payments as paid: Store ord

### expertwritten-0023 — I need to know if more information is required for Wix payment verification status for my individual

| 版本 | 锚点文档排名/字符 | Customer Care | 7 business days | Business Description | Doing Business As |
|---|---|---|---|---|---|
| v4.7 | rank 1 / 5966c | ✓1,7,9 | ✓1,3 | ✓1,2,3,6 | ✓1,2,6 |
| v4.8 | rank 1 / 5465c | ✓8,10 | ✓1,4 | ✓1,2,4,7 | ✓1,2,7 |
| v4.9cand | rank 1 / 6043c | ✓1,7,9 | ✓1,3 | ✓1,2,3,6 | ✓1,2,6 |

- `v4.7` / `Customer Care` / Doc 1 (49d9e88f, 5966c): d. If 7 business days have already passed and you've verified the information is correct and matches your bank account details, contact Wix Customer Care. We will be happy to investigate this issue further. Business account Make sure you've written your personal and company information correctly. Your first / middle / last name and your date of birth, must match those listed in your p
- `v4.7` / `Customer Care` / Doc 7 (29e6b7ed, 928c): e the toggle next to Wix Point of Sale. Note: If you’re in the United States or Canada, and you don’t see the Point of Sale option, contact Customer Care . (If required) Complete verification as necessary. You can track your verification status from your Wix Payments dashboard. Click Order Hardware under Point of Sale.
- `v4.7` / `Customer Care` / Doc 9 (1e005944, 259c): n to have one] This is no problem, Wix Payments can still complete the verification process. However, this will need to be handled via our Customer Care team . Please contact us for further assistance.
- `v4.7` / `7 business days` / Doc 1 (49d9e88f, 5966c): ID and a copy of your bank statement. These need to be uploaded to your Wix Payments Dashboard to verify your identity. This may take up to 7 business days. If you do not complete your account setup within 30 days, we will be required to suspend your Wix Payments account. Additionally, if you do not complete the setup within 60 days, any payment processed through Wix Payments will be refunded
- `v4.7` / `7 business days` / Doc 3 (3b3edb87, 1165c): me, you can accept payments through your site, but you cannot receive payouts to your bank account. The verification process can take up to 7 business days. Once it is complete, you will be able to receive any payouts accumulated during this time.
- `v4.7` / `Business Description` / Doc 1 (49d9e88f, 5966c): fication document, such as a utility bill, to confirm your address. The document must have been issued within the last 6 months. Add your Business Description: Enter your Doing Business As name (The operating name of your business) Use the dropdown menu to select your Business Type Use the text box to add a short description of your products / services Upload a color copy of your photo ID
- `v4.7` / `Business Description` / Doc 2 (5968b19f, 5759c): pired) driver's license, government issued ID card or passport. Address: You need to provide a physical address. PO boxes are not accepted. Business description: Include a brief description of your business, stating the type of products or services you sell and their prices. For more information, see our best practices for merchants. Bank account details: The name of the bank account holder needs
- `v4.7` / `Business Description` / Doc 3 (3b3edb87, 1165c): ccount. You can go back and update any of your Wix Payments account settings (personal details, business details, bank account information, business description) at any time. [To update your account settings:] Go to Accept Payments in your site's dashboard. Click Manage next to Wix Payments. Click Edit Account Details . Edit the relevant information and click Save . Tip : Use our guidelines for u
- `v4.7` / `Business Description` / Doc 6 (ef612b4f, 941c): dual/Sole Proprietorship : Select this option if you are doing business as an individual and fill in your personal details, as well as your business description. Partnership/Ltd/Liability Co./Corporation/NGO : Select this option if you are doing business as a business and fill in both your business information and your personal details. Regional account types : In some countries, other business ty
- `v4.7` / `Doing Business As` / Doc 1 (49d9e88f, 5966c): ill, to confirm your address. The document must have been issued within the last 6 months. Add your Business Description: Enter your Doing Business As name (The operating name of your business) Use the dropdown menu to select your Business Type Use the text box to add a short description of your products / services Upload a color copy of your photo ID and a bank statement to verify you
- `v4.7` / `Doing Business As` / Doc 2 (5968b19f, 5759c): account types Differences between the account types Frequently asked questions (FAQs)Individual accountsChoose this account type if you're doing business as an individual. We recommend this option if you don't have an EIN or a relevant company registration ID. If you're a sole proprietor in the United Kingdom or Italy, read below for regional differences. Payouts are sent to your personal bank
- `v4.7` / `Doing Business As` / Doc 6 (ef612b4f, 941c): ick Continue . Click Complete Setup . Select an option under Business Type : Individual/Sole Proprietorship : Select this option if you are doing business as an individual and fill in your personal details, as well as your business description. Partnership/Ltd/Liability Co./Corporation/NGO : Select this option if you are doing business as a business and fill in both your business information an
- `v4.8` / `Customer Care` / Doc 8 (29e6b7ed, 1205c): e the toggle next to Wix Point of Sale. Note: If you’re in the United States or Canada, and you don’t see the Point of Sale option, contact Customer Care. (If required) Complete verification as necessary. You can track your verification status from your Wix Payments dashboard. Click Order Hardware under Point of Sale.
- `v4.8` / `Customer Care` / Doc 10 (1e005944, 259c): n to have one] This is no problem, Wix Payments can still complete the verification process. However, this will need to be handled via our Customer Care team . Please contact us for further assistance.
- `v4.8` / `7 business days` / Doc 1 (49d9e88f, 5465c): ID and a copy of your bank statement. These need to be uploaded to your Wix Payments Dashboard to verify your identity. This may take up to 7 business days. If you do not complete your account setup within 30 days, we will be required to suspend your Wix Payments account. Additionally, if you do not complete the setup within 60 days, any payment processed through Wix Payments will be refunded
- `v4.8` / `7 business days` / Doc 4 (3b3edb87, 1165c): me, you can accept payments through your site, but you cannot receive payouts to your bank account. The verification process can take up to 7 business days. Once it is complete, you will be able to receive any payouts accumulated during this time.
- `v4.8` / `Business Description` / Doc 1 (49d9e88f, 5465c): fication document, such as a utility bill, to confirm your address. The document must have been issued within the last 6 months. Add your Business Description: ... Make sure you've written your personal and company information correctly. Your first / middle / last name and your date of birth, must match those listed in your photo ID. Double check that you've entered your bank account nu
- `v4.8` / `Business Description` / Doc 2 (5968b19f, 4360c): pired) driver's license, government issued ID card or passport. Address: You need to provide a physical address. PO boxes are not accepted. Business description: Include a brief description of your business, stating the type of products or services you sell and their prices. For more information, see our best practices for merchants. Bank account details: The name of the bank account holder needs
- `v4.8` / `Business Description` / Doc 4 (3b3edb87, 1165c): ccount. You can go back and update any of your Wix Payments account settings (personal details, business details, bank account information, business description) at any time. [To update your account settings:] Go to Accept Payments in your site's dashboard. Click Manage next to Wix Payments. Click Edit Account Details . Edit the relevant information and click Save . Tip : Use our guidelines for u
- `v4.8` / `Business Description` / Doc 7 (ef612b4f, 1613c): idual/Sole Proprietorship: Select this option if you are doing business as an individual and fill in your personal details, as well as your business description. Partnership/Ltd/Liability Co./Corporation/NGO: Select this option if you are doing business as a business and fill in both your business information and your personal details. Regional account types: In some countries, other business type
- `v4.8` / `Doing Business As` / Doc 1 (49d9e88f, 5465c): k account number(s) correctly. Your company's name and its registration number/tax ID must match the company's registered information. Your Doing Business As name should match what appears on your customers' statements. Enter a physical address to verify your account. PO Boxes are not accepted as a valid address. Upload an address verification document, such as a utility bill, to confirm your a
- `v4.8` / `Doing Business As` / Doc 2 (5968b19f, 4360c): account types Differences between the account types Frequently asked questions (FAQs)Individual accountsChoose this account type if you're doing business as an individual. We recommend this option if you don't have an EIN or a relevant company registration ID. If you're a sole proprietor in the United Kingdom or Italy, read below for regional differences. Payouts are sent to your personal bank
- `v4.8` / `Doing Business As` / Doc 7 (ef612b4f, 1613c): k Continue. Click Complete Setup. Select an option under Business Type: Individual/Sole Proprietorship: Select this option if you are doing business as an individual and fill in your personal details, as well as your business description. Partnership/Ltd/Liability Co./Corporation/NGO: Select this option if you are doing business as a business and fill in both your business information and
- `v4.9cand` / `Customer Care` / Doc 1 (49d9e88f, 6043c): ve been issued within the last 6 months. Add your Business Description: ... is correct and matches your bank account details, contact Wix Customer Care. We will be happy to investigate this issue further. Business account Make sure you've written your personal and company information correctly. Your first / middle / last name and your date of birth, must match those listed in your p
- `v4.9cand` / `Customer Care` / Doc 7 (29e6b7ed, 928c): e the toggle next to Wix Point of Sale. Note: If you’re in the United States or Canada, and you don’t see the Point of Sale option, contact Customer Care . (If required) Complete verification as necessary. You can track your verification status from your Wix Payments dashboard. Click Order Hardware under Point of Sale.
- `v4.9cand` / `Customer Care` / Doc 9 (1e005944, 259c): n to have one] This is no problem, Wix Payments can still complete the verification process. However, this will need to be handled via our Customer Care team . Please contact us for further assistance.
- `v4.9cand` / `7 business days` / Doc 1 (49d9e88f, 6043c): ID and a copy of your bank statement. These need to be uploaded to your Wix Payments Dashboard to verify your identity. This may take up to 7 business days. If you do not complete your account setup within 30 days, we will be required to suspend your Wix Payments account. Additionally, if you do not complete the setup within 60 days, any payment processed through Wix Payments will be refunded
- `v4.9cand` / `7 business days` / Doc 3 (3b3edb87, 1165c): me, you can accept payments through your site, but you cannot receive payouts to your bank account. The verification process can take up to 7 business days. Once it is complete, you will be able to receive any payouts accumulated during this time.
- `v4.9cand` / `Business Description` / Doc 1 (49d9e88f, 6043c): fication document, such as a utility bill, to confirm your address. The document must have been issued within the last 6 months. Add your Business Description: ... is correct and matches your bank account details, contact Wix Customer Care. We will be happy to investigate this issue further. Business account Make sure you've written your personal and company information correctly. Your fir
- `v4.9cand` / `Business Description` / Doc 2 (5968b19f, 5754c): pired) driver's license, government issued ID card or passport. Address: You need to provide a physical address. PO boxes are not accepted. Business description: Include a brief description of your business, stating the type of products or services you sell and their prices. For more information, see our best practices for merchants. Bank account details: The name of the bank account holder needs
- `v4.9cand` / `Business Description` / Doc 3 (3b3edb87, 1165c): ccount. You can go back and update any of your Wix Payments account settings (personal details, business details, bank account information, business description) at any time. [To update your account settings:] Go to Accept Payments in your site's dashboard. Click Manage next to Wix Payments. Click Edit Account Details . Edit the relevant information and click Save . Tip : Use our guidelines for u
- `v4.9cand` / `Business Description` / Doc 6 (ef612b4f, 941c): dual/Sole Proprietorship : Select this option if you are doing business as an individual and fill in your personal details, as well as your business description. Partnership/Ltd/Liability Co./Corporation/NGO : Select this option if you are doing business as a business and fill in both your business information and your personal details. Regional account types : In some countries, other business ty
- `v4.9cand` / `Doing Business As` / Doc 1 (49d9e88f, 6043c): k account number(s) correctly. Your company's name and its registration number/tax ID must match the company's registered information. Your Doing Business As name should match what appears on your customers' statements. Enter a physical address to verify your account. PO Boxes are not accepted as a valid address. Upload an address verification document, such as a utility bill, to confirm your a
- `v4.9cand` / `Doing Business As` / Doc 2 (5968b19f, 5754c): account types Differences between the account types Frequently asked questions (FAQs)Individual accountsChoose this account type if you're doing business as an individual. We recommend this option if you don't have an EIN or a relevant company registration ID. If you're a sole proprietor in the United Kingdom or Italy, read below for regional differences. Payouts are sent to your personal bank
- `v4.9cand` / `Doing Business As` / Doc 6 (ef612b4f, 941c): ick Continue . Click Complete Setup . Select an option under Business Type : Individual/Sole Proprietorship : Select this option if you are doing business as an individual and fill in your personal details, as well as your business description. Partnership/Ltd/Liability Co./Corporation/NGO : Select this option if you are doing business as a business and fill in both your business information an

### expertwritten-0180 — Im having trouble getting my dynamic list page to show items alphabetically on the published site, e

| 版本 | 锚点文档排名/字符 | Read & Write | Read and Write | Write mode | Mirror on Site | A-Z |
|---|---|---|---|---|---|---|
| v4.7 | （金标未进 Top-10） | ✓1 | — | ✓1 | ✓1,7,9 | — |
| v4.8 | （金标未进 Top-10） | — | — | ✓1 | ✓1,7,9 | — |
| v4.9cand | （金标未进 Top-10） | — | — | ✓1 | ✓1,7,9 | — |

- `v4.7` / `Read & Write` / Doc 1 (76ed3ff1, 4036c): the dataset override the order from your mirrored collection. You can only apply filters and sorts to datasets that are set to the Read or Read & Write mode.In this article, learn more about: Adding filters to datasets to include or exclude items from your live site Adding sort conditions to control the order of items on your live site Frequently asked questions (FAQs)Adding filters to y
- `v4.7` / `Write mode` / Doc 1 (76ed3ff1, 4036c): taset override the order from your mirrored collection. You can only apply filters and sorts to datasets that are set to the Read or Read & Write mode.In this article, learn more about: Adding filters to datasets to include or exclude items from your live site Adding sort conditions to control the order of items on your live site Frequently asked questions (FAQs)Adding filters to your d
- `v4.7` / `Mirror on Site` / Doc 1 (76ed3ff1, 4036c): collection items. Filters and sorts you add to the dataset have no effect on how items appear in your collection views. If you enable the "Mirror on Site" feature to use the collection's order on your live site, sorts you add to the dataset override the order from your mirrored collection. You can only apply filters and sorts to datasets that are set to the Read or Read & Write mode.In this
- `v4.7` / `Mirror on Site` / Doc 7 (163d579a, 891c): y were added to the collection, with newer items at the top. You can use the same order in your collection as on your live site by enabling Mirror on Site. If enabled, any sorts you've added to datasets continue to affect the order of items on your live site and override the order of your mirrored collection view.
- `v4.7` / `Mirror on Site` / Doc 9 (380c5164, 985c): ch connected items display: Tip: Alternatively, you can display items in the same order as they appear in your collection view by enabling 'Mirror on Site' . If you've enabled 'Mirror on Site', you can add sorts to the dataset to override the order used in your collection. Click + Add new sort . Click the Field drop-down and choose the field you want to sort. Click the Order drop-down and ch
- `v4.8` / `Write mode` / Doc 1 (76ed3ff1, 4107c): r sorting the collection items. Filters and sorts you add to the dataset have no effect on how items appear in your collection views. ... & Write mode.In this article, learn more about: Adding filters to datasets to include or exclude items from your live site Adding sort conditions to control the order of items on your live site Frequently asked questions (FAQs)Adding filters to your d
- `v4.8` / `Mirror on Site` / Doc 1 (76ed3ff1, 4107c): control the order in which the items appear on your site. Dataset sorts override the order in any collections in which you've enabled the "Mirror on Site" feature. However, dataset sorts do not affect the order in which items appear in your collection views. Wix EditorStudio Editor Go to the relevant page in your editor. Go to the relevant dataset settings: Click CMS on the left. Cli
- `v4.8` / `Mirror on Site` / Doc 7 (163d579a, 891c): y were added to the collection, with newer items at the top. You can use the same order in your collection as on your live site by enabling Mirror on Site. If enabled, any sorts you've added to datasets continue to affect the order of items on your live site and override the order of your mirrored collection view.
- `v4.8` / `Mirror on Site` / Doc 9 (380c5164, 985c): ch connected items display: Tip: Alternatively, you can display items in the same order as they appear in your collection view by enabling 'Mirror on Site' . If you've enabled 'Mirror on Site', you can add sorts to the dataset to override the order used in your collection. Click + Add new sort . Click the Field drop-down and choose the field you want to sort. Click the Order drop-down and ch
- `v4.9cand` / `Write mode` / Doc 1 (76ed3ff1, 4107c): r sorting the collection items. Filters and sorts you add to the dataset have no effect on how items appear in your collection views. ... & Write mode.In this article, learn more about: Adding filters to datasets to include or exclude items from your live site Adding sort conditions to control the order of items on your live site Frequently asked questions (FAQs)Adding filters to your d
- `v4.9cand` / `Mirror on Site` / Doc 1 (76ed3ff1, 4107c): control the order in which the items appear on your site. Dataset sorts override the order in any collections in which you've enabled the "Mirror on Site" feature. However, dataset sorts do not affect the order in which items appear in your collection views. Wix EditorStudio Editor Go to the relevant page in your editor. Go to the relevant dataset settings: Click CMS on the left. Cli
- `v4.9cand` / `Mirror on Site` / Doc 7 (163d579a, 891c): y were added to the collection, with newer items at the top. You can use the same order in your collection as on your live site by enabling Mirror on Site. If enabled, any sorts you've added to datasets continue to affect the order of items on your live site and override the order of your mirrored collection view.
- `v4.9cand` / `Mirror on Site` / Doc 9 (380c5164, 985c): ch connected items display: Tip: Alternatively, you can display items in the same order as they appear in your collection view by enabling 'Mirror on Site' . If you've enabled 'Mirror on Site', you can add sorts to the dataset to override the order used in your collection. Click + Add new sort . Click the Field drop-down and choose the field you want to sort. Click the Order drop-down and ch

## 2. 60 题差异扫描（v4.9 相对两版）

> 标注口径：`保留` = 金标正文未缩短且无 30 字以上关键句丢失；`恢复` = 候选金标正文长于 v4.8；`回退` = 金标正文缩短 >200 字或相对 v4.8 丢失 ≥1 句 30 字以上文本；其余记 `平`。

| qid | 排序变动(v8→cand) | 金标正文 v7/v8/cand | 丢失句(v8→cand) | 判定 |
|---|---|---:|---:|---|
| 0005 | 3 | 10341/10281/10281 | 0 | 保留 |
| 0007 | 0 | 2714/2714/2714 | 0 | 平 |
| 0009 | 4 | 9148/9463/9463 | 0 | 保留 |
| 0014 | 3 | 7420/7375/7375 | 0 | 保留 |
| 0015 | 7 | 6808/5858/6739 | 32 | 恢复 |
| 0018 | 5 | 0/0/0 | 0 | 保留 |
| 0019 | 6 | 2057/2057/2057 | 0 | 保留 |
| 0023 | 8 | 5966/5465/6043 | 35 | 恢复 |
| 0026 | 2 | 262/262/262 | 0 | 保留 |
| 0030 | 5 | 1960/1960/1960 | 0 | 保留 |
| 0031 | 0 | 3408/3719/3719 | 0 | 保留 |
| 0036 | 0 | 1489/1489/1489 | 0 | 平 |
| 0038 | 9 | 2571/2571/2571 | 0 | 保留 |
| 0039 | 2 | 7666/7733/7733 | 0 | 保留 |
| 0044 | 6 | 2095/2095/2095 | 0 | 保留 |
| 0045 | 2 | 6126/6126/6126 | 0 | 保留 |
| 0050 | 3 | 3758/3758/3758 | 0 | 保留 |
| 0053 | 0 | 839/839/839 | 0 | 平 |
| 0056 | 4 | 3326/3796/3796 | 0 | 保留 |
| 0060 | 0 | 3267/3267/3267 | 0 | 平 |
| 0062 | 4 | 8049/8141/8141 | 0 | 保留 |
| 0063 | 6 | 3343/3343/3343 | 0 | 保留 |
| 0067 | 6 | 4299/6391/4299 | 35 | 回退 |
| 0068 | 0 | 7055/7285/7285 | 0 | 保留 |
| 0070 | 0 | 4091/4091/4091 | 0 | 平 |
| 0077 | 0 | 1765/1765/1765 | 0 | 平 |
| 0078 | 0 | 853/853/853 | 0 | 平 |
| 0081 | 0 | 0/0/0 | 0 | 平 |
| 0085 | 4 | 1350/3529/1350 | 28 | 回退 |
| 0089 | 0 | 935/935/935 | 0 | 平 |
| 0095 | 7 | 2973/2973/2973 | 13 | 回退 |
| 0105 | 2 | 3969/3969/3969 | 0 | 保留 |
| 0111 | 8 | 3427/1637/3427 | 24 | 恢复 |
| 0112 | 3 | 5770/6010/6010 | 0 | 保留 |
| 0114 | 5 | 2541/2541/2541 | 26 | 回退 |
| 0118 | 6 | 1332/3783/1332 | 37 | 回退 |
| 0120 | 0 | 1256/1256/1256 | 0 | 平 |
| 0127 | 2 | 0/0/0 | 3 | 回退 |
| 0129 | 0 | 2008/2008/2008 | 0 | 平 |
| 0130 | 10 | 4457/4457/4457 | 17 | 回退 |
| 0138 | 0 | 775/775/775 | 0 | 平 |
| 0141 | 3 | 1274/1274/1274 | 0 | 保留 |
| 0142 | 0 | 2146/2146/2146 | 0 | 平 |
| 0144 | 6 | 4395/4395/4395 | 0 | 保留 |
| 0145 | 0 | 1658/1658/1658 | 0 | 平 |
| 0152 | 5 | 1854/1854/1854 | 27 | 回退 |
| 0159 | 2 | 2172/2172/2172 | 0 | 保留 |
| 0160 | 0 | 3267/3267/3267 | 0 | 平 |
| 0165 | 0 | 4462/4462/4462 | 0 | 平 |
| 0180 | 0 | 0/0/0 | 0 | 平 |
| 0181 | 3 | 924/924/924 | 0 | 保留 |
| 0183 | 10 | 0/0/0 | 31 | 回退 |
| 0186 | 10 | 4574/4574/4574 | 0 | 保留 |
| 0187 | 0 | 3892/4091/4091 | 0 | 保留 |
| 0190 | 6 | 4193/5183/4257 | 25 | 回退 |
| 0193 | 8 | 7785/7974/7974 | 0 | 保留 |
| 0194 | 0 | 5635/7982/7982 | 0 | 保留 |
| 0195 | 6 | 5550/7533/5550 | 44 | 回退 |
| 0197 | 3 | 1649/1649/1649 | 0 | 保留 |
| 0199 | 7 | 1432/1432/1432 | 37 | 回退 |

### 回退候选的人工核对清单（丢失句逐字）

**expertwritten-0067**（金标正文 6391 → 4299）
- Doc 9dbf43e1: Go to Payouts in your site's dashboard.
- Doc 9dbf43e1: The pending period usually lasts between 2-5 business days, and exists to protect your business, your customers and Wix Payments from fraudulent activity.
- Doc 9dbf43e1: Payouts are funds transferred from Wix Payments to your bank account.Important:
- Doc 9dbf43e1: In order to receive payouts to your bank account, your account status must be Active.

**expertwritten-0085**（金标正文 3529 → 1350）
- Doc c260289b: Together, you can discuss the project details and price to decide if you'd like to hire them.Important:Before you hire a Wix Professional, make sure to discuss and agree on the price and payment method that works for both of you.
- Doc c260289b: Promote your website, launch email marketing campaigns, and get found in Google by hiring a marketing specialist.
- Doc c260289b: Enhance your brand, get your logo designed, and create a graphic language for your business by hiring a graphic designer.
- Doc c260289b: We'll review your request and match you with Professionals that best suit your needs.

**expertwritten-0095**（金标正文 2973 → 2973）
- Doc 4494029b: Learn how to hide the header and footerCan I move the footer up my page?Absolutely.
- Doc 4494029b: You can freeze the footer so that it is always visible on your pages, even when visitors scroll through them.Customizing the footer further personalizes your site and enhances your brand, even when your visitors have reached the bottom of the page.
- Doc 4494029b: You can adjust the color and corners, as well as add a border and shadow.
- Doc 4494029b: Learn how to attach elements to your site's footerWant to remove an element from the footer?Drag and drop the element away from the footer and onto another area of your site.Customize your footer to suit your siteCustomize the footer to match your site's theme

**expertwritten-0114**（金标正文 2541 → 2541）
- Doc b5ca3940: Create different menus for different areas of your site, with multiple levels of navigation to stay organized.
- Doc b5ca3940: Learn how to create sub-dropdown-itemsNote:It is only possible to create sub-sub-items with horizontal menus you have manually added from the Add Elements panel.
- Doc b5ca3940: Learn more about customizing the design of a horizontal menu Learn more about customizing the design of a vertical menuSet the layoutYou can also adjust the layout of the advanced menu to display items in a way that complement your page's structure.
- Doc b5ca3940: They are not available on menus that come with your chosen site template, or on vertical menus.Display additional contentAs well as sub-navigation options, you can also display additional content as part of your menu experience.

**expertwritten-0118**（金标正文 3783 → 1332）
- Doc 50d02c7c: Choose a backup verification method (if required).
- Doc 50d02c7c: Click Next on the pop-up in your browser.
- Doc 50d02c7c: Enter your Wix password in the pop-up after clicking Enable.
- Doc 50d02c7c: Scroll down to 2-Step verification.

**expertwritten-0127**（金标正文 0 → 0）
- Doc 64b2f513: You can customize the text and image that display when you share your site's pages on social networks.Tip:You can also customize your page's Twitter Settings to display a different text and image for pages that you share on Twitter.
- Doc 64b2f513: To change your social share settings:
- Doc 64b2f513: Wix automatically adds Social Share meta tags (known as open graph or og tags) to your pages so that search engines and social networks display them properly.

**expertwritten-0130**（金标正文 4457 → 4457）
- Doc caa0f14d: Site Menu Anchor Menu Language Menu Members Area MenusSite MenuA site menu is an essential part of your website.
- Doc caa0f14d: You can change the text on the menu item by changing the anchor names.
- Doc caa0f14d: All of our templates have a site menu already installed on them, but if you have started a website from scratch, make sure to add one.Learn about menus on multi-page websitesOn a multi-page website, the items on the menu display the names of the pages on your 
- Doc caa0f14d: Learn how to add a Members Area to your site.

**expertwritten-0152**（金标正文 1854 → 1854）
- Doc 4f282251: <meta property=”og:image” content=” “/>By default, there is no image unless you have already added an og:image for the entire site.og:urlYour page's URL when it's shared on social networks.
- Doc 4f282251: Your main site address.Other Pages:
- Doc 4f282251: <meta property=”og:url” content=”{{your-page-url}}“/>The default is your Page URL.og:image:heightog:image:widthThe width and height (in pixels) of your Social Image.
- Doc 4f282251: to your site's pages so that search engines and social networks display them properly.

**expertwritten-0183**（金标正文 0 → 0）
- Doc d7bb4266: Keep your collections neatly organized for easy access by placing them in folders.
- Doc d7bb4266: Create advanced indexes to speed up collection queries and prevent duplicates.
- Doc d7bb4266: Watch the video below for an overview on building dynamic content with Wix Studio.
- Doc d7bb4266: These are automatically created for every item in your page's connected collection.

**expertwritten-0190**（金标正文 5183 → 4257）
- Doc b59b43bd: Connect user input elements to a dataset with the dataset mode set to
- Doc b59b43bd: When you create the URL for a dynamic list page, you can use fields in your collection that identify a group of items in your collection.Dynamic item pageA dynamic item page is a dynamic page that is used to display one item from your collection at a time.
- Doc b59b43bd: The most common way visitors modify collection content from the live site is with input elements set to collect content.
- Doc b59b43bd: Dynamic list pageA dynamic list page is a dynamic page that is used to display a number of items from your collection that all match the same criteria.

**expertwritten-0195**（金标正文 7533 → 5550）
- Doc 7c0a5997: Each role comes with a set of permissions, so you can control who can make changes to your site and dashboard.
- Doc 7c0a5997: Can access the Dashboard to manage site settings and apps but cannot edit the siteFeature requests:
- Doc 7c0a5997: Can view and manage store products, categories, orders, sales channels, store settings, shipping and tax.
- Doc 7c0a5997: Posts must be approved and published by a Blog Editor or site owner.Learn more about adding writers and editors in Wix BlogBookings RolesBookings Admin:

**expertwritten-0199**（金标正文 1432 → 1432）
- Doc b201f5cc: This is the engine-room of your website; allowing you to decide how site visitors and search engines view your pages.
- Doc b201f5cc: Get extra control of your Wix site by using Page Settings.
- Doc b201f5cc: You can choose a different name for your page, make it your homepage and manage how frequently this page should be cached.
- Doc b201f5cc: Occasionally, you may want to alter this layout for a page that is still under construction, displaying a single image or other reasons.To remove the header and footer from a specific page, click No Header & Footer in the Layout tab.To edit the Layout tab:

### 恢复/保留中相对 v4.7 仍有丢失句的题

**expertwritten-0005**: Doc 163d579a: Hiding and filtering fields in your collection view does not affect the content on your live site, which connects via datasets. / Doc 163d579a: You can, however, use Status fields to make items visible or hidden on your live site. / Doc 163d579a: Before making adjustments to your collection, you can create a custom collection view that keeps the same filters and sorts for you and site collaborators to use later.Important:
**expertwritten-0009**: Doc 5382d492: Payments below this amount will not be processed. / Doc 5382d492: For PayPal in the US, the threshold is $1 For PayPal in the UK, the threshold is £1Still need help?If after trying the troubleshooting steps above, your payments are still showing 
**expertwritten-0014**: Doc 3407d197: There is a 3,000-character limit for plan policies. / Doc 3407d197: Choose the duration from the Length of Plan drop-down: / Doc 3407d197: Creating a free plan Enabling guest checkoutCreating a free planFree plans are a great way for potential clients to get to know you and your business.
**expertwritten-0015**: Doc 52529928: Then choose what you want to display: / Doc 52529928: Depending on the layout, choose the position, shape and cropping of the images in your Service List. / Doc 52529928: Enable the toggle to show the current status of a course, for example, "6 spots left" or "fully booked".
**expertwritten-0023**: Doc 49d9e88f: Allow 7 business days for the account to be verified. / Doc 49d9e88f: Upload a document that proves the validity and ownership of the VAT ID/Business ID/Tax ID/EIN during registration. / Doc 49d9e88f: Use the dropdown menu to select your Business Type Use the text box to add a short description of your products / services Upload a color copy of your photo ID and bank statement t
**expertwritten-0031**: Doc a4bf9c1c: Wix is made aware of the chargeback only after it has occurred, and will update your account with relevant information as we receive it.Any chargeback requires an investment of tim / Doc a4bf9c1c: Your customer claims they've received a counterfeit productYour customer (or another third party) claims that they've received a product that turned out to be counterfeit. / Doc a4bf9c1c: 15.00 CAD European Union:15.00 EUR Switzerland:
**expertwritten-0039**: Doc 869c8a20: Step 1 | Set up your default Booking FormThe default booking form appears for all services, unless you create a custom booking form for a specific service. / Doc 869c8a20: Select the Make this a required field checkbox to make specific details mandatory before booking. / Doc 869c8a20: Go to Booking Form in your site's dashboard.
**expertwritten-0062**: Doc 1c468e44: Choose what you want to displayClick the Display tab and then select or deselect checkboxes to show or hide gallery elements.Select your settingsClick the Settings tab and customiz / Doc 1c468e44: Learn more about product pre-orders. / Doc 1c468e44: Relevant if you chose Load More button or Infinite scroll as the scroll behavior in the Settings tab.Add filtersClick the Filters tab to enable and customize filters.
**expertwritten-0063**: Doc 37fcbc2d: Click the element you want to add to your screen. / Doc 37fcbc2d: Tap the Search icon to look for specific elements. / Doc 37fcbc2d: (If needed) Switch to editing a different mobile app:
**expertwritten-0068**: Doc 2696ba43: If it's not, the recipient won't receive an email (even if the automation was set up correctly).Issues with Wix FormsStep 1 | Check that the form was successfully submittedYou'll b / Doc 91eeefd4: no-reply@test.wixshoutout.com If you have not set a confirmed reply-to email: / Doc 91eeefd4: @automations.ascendbywix.com If you have set a confirmed reply-to email:
**expertwritten-0112**: Doc 7e10270b: Your ad is no longer shown on Google. / Doc 7e10270b: Click Manage Spend & Credits at the top to update your monthly subscription or adjust your daily spend across all campaigns you're running.Ad credits for live or paused campaignsWh / Doc 7e10270b: As soon as you pause, the following changes happen:
**expertwritten-0187**: Doc 90eae85f: Write and design your email, send it from your preferred address so recipients know who to reply to, set your email type to determine how or when your recipients can mute or unsubs / Doc 90eae85f: Non-essential business information or marketing content. / Doc 90eae85f: Based on the purpose of your email, you can choose between 3 different types:
**expertwritten-0193**: Doc 56814096: Click the More Actions icon next to the relevant page. / Doc 56814096: Click the More Actions icon on canonical. / Doc 56814096: Click Apply.Check if your page has a "noindex" robots meta tagThe robots meta tag is a piece of HTML code that lets you use instructions (known as directives) to tell search engine
**expertwritten-0194**: Doc 49d9e88f: We review your information and your site's content to ensure that your business complies with our list of prohibited products and services. / Doc 49d9e88f: The country where your company is registered must match the country where your company's bank is located. / Doc 49d9e88f: This must be the same country in which you complete your Wix Payments account setup.Verification processThe verification process requires you to submit your details for account set
