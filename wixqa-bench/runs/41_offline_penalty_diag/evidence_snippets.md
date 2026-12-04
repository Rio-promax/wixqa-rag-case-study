# 关键证据逐字片段（v4.7 / v4.8 / v4.9 候选）

## expertwritten-0031
Q: I need to track the status of chargeback #1124381935-1.
GOLD: To track the status of a given chargeback, you need to access your Wix Payments dashboard. Once there, you can monitor the status of your chargeback by looking for the relevant payment. The possible statuses include 'Action needed', 'Expires in X days', 'Expired', 'Final', 'Accepted', 'Disputed', 'Lost', and 'Won'. 

### v4.7
- `Lost` @ Doc 7 / b9252e3b / body=2156:
  liable for fees incurred as a result of the chargeback. Learn more in our Terms of Use. Any data that relies on purchased features could be lost.Important:Before filing a dispute with your bank or credit card company, always contact Wix Customer Care with any questions concerning a charge from Wix.Chargebacks for Premium plan paymentsIf you perform a chargeback for a payment made f
- `Disputed` @ Doc 2 / 2d70240c / body=3631:
  ing: Funds coming into your account for a sale. Refund: Funds leaving your account due to a sale being refunded. Chargeback: A customer has disputed your charge with his card provider or bank. The funds have been returned to the customer's account. Note: Chargebacks are decided by the credit card provider / bank, and not by Wix. Funds Transfer: If your account has a negative balance, W
- `Disputed` @ Doc 3 / 168d1be8 / body=2422:
  r payout. Declined: The transaction has been declined. Refunded: The payment has been refunded to your customer. Chargeback: A customer has disputed your charge with his card provider or bank. The funds have been returned to the customer's account. Learn more about chargebacksNote: Only active statuses appear in the payments list; e.g. if you didn't receive a Chargeback, you won’t see
- `Disputed` @ Doc 6 / 90c0f190 / body=754:
  demand made by a credit card or BNPL provider for a merchant to return funds to a customer when they report a transaction as fraudulent or disputed. Unlike a regular refund request, where it's just between you and your customer, a chargeback also involves banks and payment networks (e.g. Visa, Mastercard, Affirm, etc.). Any chargeback requires an investment of time and resources from
- `Action needed` @ Doc 2 / 2d70240c / body=3631:
  r to chargeback a payment, and the request is sent by the bank to Wix Payments, the payment appears in the payments dashboard in Status as: Action Needed. Once the funds are settled to the card issuer, the status of the payment changes to Chargeback. Should the merchant (you) dispute a chargeback and the bank accepts the dispute, the payment appears in the payments dashboard in Status as: C
- `Won` @ Doc 2 / 2d70240c / body=3631:
  hboard in Status as: Chargeback In Dispute. Once the card issuer pays the funds back to Wix the status of the payment changes to Chargeback Won, which means the chargeback was reversed.Payment Table FieldsThe table has the following fields: Order Date: The date in which the order was placed. Customer: The name of the customer who placed the order. Product/Service: A description o
- `Won` @ Doc 3 / 168d1be8 / body=2422:
  s account. Learn more about chargebacksNote: Only active statuses appear in the payments list; e.g. if you didn't receive a Chargeback, you won’t see it in the filter options. Manual (Offline) PaymentsIf you're receiving payments using the manual (offline) method, they will only appear in the payments list if you mark them as paid.See how to mark manual payments as paid: Store ord

### v4.8
- `Expires in` @ Doc 1 / a4bf9c1c / body=3719:
  ded: You received a chargeback and can choose whether to accept it or dispute it. You're still within the timeframe to submit the dispute. Expires in "X" days: You received a chargeback and can choose whether to accept it or dispute it. You have the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now fin
- `Expires in` @ Doc 2 / 2d70240c / body=3785:
  ded: You received a chargeback and can choose whether to accept it or dispute it. You're still within the timeframe to submit the dispute. Expires in "X" days: You received a chargeback and can choose whether to accept it or dispute it. You have the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now fin
- `Expired` @ Doc 1 / a4bf9c1c / body=3719:
  : You received a chargeback and can choose whether to accept it or dispute it. You have the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and a
- `Expired` @ Doc 2 / 2d70240c / body=3785:
  : You received a chargeback and can choose whether to accept it or dispute it. You have the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and a
- `Final` @ Doc 1 / a4bf9c1c / body=3719:
  e to dispute a chargebackUnder the chargeback reason you can see the deadline for filing a dispute. After this date, the chargeback becomes final and you will no longer have the option to dispute. Below are the different timeframes for disputing a chargeback and receiving a resolution. Wix Payments and its payment processors (Adyen/Stripe) define these timeframes, which means they m
- `Final` @ Doc 2 / 2d70240c / body=3785:
  the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and accepted the claim. The funds remain with your customer. Disputed: You received a ch
- `Accepted` @ Doc 1 / a4bf9c1c / body=3719:
  eback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and accepted the claim. The funds remain with your customer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant card or BNPL provider. Lost: The card or BN
- `Accepted` @ Doc 2 / 2d70240c / body=3785:
  eback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and accepted the claim. The funds remain with your customer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant credit card issuer. Lost: The bank and the
- `Lost` @ Doc 1 / a4bf9c1c / body=3719:
  ustomer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant card or BNPL provider. Lost: The card or BNPL provider have reviewed your dispute and found your evidence insufficient to prove the charge is legitimate. The funds will remain with the customer, and you will not be able to dispute the decision through Wix Payments. W
- `Lost` @ Doc 2 / 2d70240c / body=3785:
  r customer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant credit card issuer. Lost: The bank and the credit card issuer have reviewed your dispute and found your evidence insufficient to prove the charge is legitimate. The funds will remain with the customer, and you will not be able to dispute the decision through Wix P
- `Lost` @ Doc 7 / b9252e3b / body=2156:
  liable for fees incurred as a result of the chargeback. Learn more in our Terms of Use. Any data that relies on purchased features could be lost.Important:Before filing a dispute with your bank or credit card company, always contact Wix Customer Care with any questions concerning a charge from Wix.Chargebacks for Premium plan paymentsIf you perform a chargeback for a payment made f
- `Disputed` @ Doc 1 / a4bf9c1c / body=3719:
  ute it. This status cannot be changed. Accepted: You received a chargeback and accepted the claim. The funds remain with your customer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant card or BNPL provider. Lost: The card or BNPL provider have reviewed your dispute and found your evidence insufficient to prove the charge is l
- `Disputed` @ Doc 2 / 2d70240c / body=3785:
  ing: Funds coming into your account for a sale. Refund: Funds leaving your account due to a sale being refunded. Chargeback: A customer has disputed your charge with his card provider or bank. The funds have been returned to the customer's account. Note: Chargebacks are decided by the credit card provider / bank, and not by Wix. Funds Transfer: If your account has a negative balance, W
- `Disputed` @ Doc 3 / 168d1be8 / body=2422:
  r payout. Declined: The transaction has been declined. Refunded: The payment has been refunded to your customer. Chargeback: A customer has disputed your charge with his card provider or bank. The funds have been returned to the customer's account. Learn more about chargebacksNote: Only active statuses appear in the payments list; e.g. if you didn't receive a Chargeback, you won’t see
- `Disputed` @ Doc 6 / 90c0f190 / body=754:
  demand made by a credit card or BNPL provider for a merchant to return funds to a customer when they report a transaction as fraudulent or disputed. Unlike a regular refund request, where it's just between you and your customer, a chargeback also involves banks and payment networks (e.g. Visa, Mastercard, Affirm, etc.). Any chargeback requires an investment of time and resources from
- `Action needed` @ Doc 1 / a4bf9c1c / body=3719:
  oard. Go to your Wix Payments dashboard and see the status next to the relevant payment. The possible chargeback statuses are listed below. Action needed: You received a chargeback and can choose whether to accept it or dispute it. You're still within the timeframe to submit the dispute. Expires in "X" days: You received a chargeback and can choose whether to accept it or dispute it. You h
- `Action needed` @ Doc 2 / 2d70240c / body=3785:
  der has been made without the cardholder’s knowledge or permission. Consider refunding the payment and holding off on fulfilling the order. Action needed: You received a chargeback and can choose whether to accept it or dispute it. You're still within the timeframe to submit the dispute. Expires in "X" days: You received a chargeback and can choose whether to accept it or dispute it. You h
- `Won` @ Doc 1 / a4bf9c1c / body=3719:
  e the charge is legitimate. The funds will remain with the customer, and you will not be able to dispute the decision through Wix Payments. Won: The card or BNPL provider have reviewed your dispute and decided to recognize the payment as a legitimate charge. The funds will return to your Wix Payments account along with the chargeback fee.Note:﻿﻿The Payment ID visible in your payme
- `Won` @ Doc 2 / 2d70240c / body=3785:
  e the charge is legitimate. The funds will remain with the customer, and you will not be able to dispute the decision through Wix Payments. Won: The bank and the credit card issuer have reviewed your dispute and decided to recognize the payment as a legitimate charge. The funds will return to your Wix Payments account along with the chargeback fee.Note:The Payment ID visible in yo
- `Won` @ Doc 3 / 168d1be8 / body=2422:
  s account. Learn more about chargebacksNote: Only active statuses appear in the payments list; e.g. if you didn't receive a Chargeback, you won’t see it in the filter options. Manual (Offline) PaymentsIf you're receiving payments using the manual (offline) method, they will only appear in the payments list if you mark them as paid.See how to mark manual payments as paid: Store ord

### v4.9cand
- `Expires in` @ Doc 1 / a4bf9c1c / body=3719:
  ded: You received a chargeback and can choose whether to accept it or dispute it. You're still within the timeframe to submit the dispute. Expires in "X" days: You received a chargeback and can choose whether to accept it or dispute it. You have the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now fin
- `Expires in` @ Doc 2 / 2d70240c / body=3785:
  ded: You received a chargeback and can choose whether to accept it or dispute it. You're still within the timeframe to submit the dispute. Expires in "X" days: You received a chargeback and can choose whether to accept it or dispute it. You have the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now fin
- `Expired` @ Doc 1 / a4bf9c1c / body=3719:
  : You received a chargeback and can choose whether to accept it or dispute it. You have the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and a
- `Expired` @ Doc 2 / 2d70240c / body=3785:
  : You received a chargeback and can choose whether to accept it or dispute it. You have the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and a
- `Final` @ Doc 1 / a4bf9c1c / body=3719:
  e to dispute a chargebackUnder the chargeback reason you can see the deadline for filing a dispute. After this date, the chargeback becomes final and you will no longer have the option to dispute. Below are the different timeframes for disputing a chargeback and receiving a resolution. Wix Payments and its payment processors (Adyen/Stripe) define these timeframes, which means they m
- `Final` @ Doc 2 / 2d70240c / body=3785:
  the indicated number of days to submit the dispute. Expired: The time frame for filing a dispute has passed. The chargeback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and accepted the claim. The funds remain with your customer. Disputed: You received a ch
- `Accepted` @ Doc 1 / a4bf9c1c / body=3719:
  eback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and accepted the claim. The funds remain with your customer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant card or BNPL provider. Lost: The card or BN
- `Accepted` @ Doc 2 / 2d70240c / body=3785:
  eback's status is now final and cannot be changed. Final: You received a chargeback but cannot dispute it. This status cannot be changed. Accepted: You received a chargeback and accepted the claim. The funds remain with your customer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant credit card issuer. Lost: The bank and the
- `Lost` @ Doc 1 / a4bf9c1c / body=3719:
  ustomer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant card or BNPL provider. Lost: The card or BNPL provider have reviewed your dispute and found your evidence insufficient to prove the charge is legitimate. The funds will remain with the customer, and you will not be able to dispute the decision through Wix Payments. W
- `Lost` @ Doc 2 / 2d70240c / body=3785:
  r customer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant credit card issuer. Lost: The bank and the credit card issuer have reviewed your dispute and found your evidence insufficient to prove the charge is legitimate. The funds will remain with the customer, and you will not be able to dispute the decision through Wix P
- `Lost` @ Doc 7 / b9252e3b / body=2156:
  liable for fees incurred as a result of the chargeback. Learn more in our Terms of Use. Any data that relies on purchased features could be lost.Important:Before filing a dispute with your bank or credit card company, always contact Wix Customer Care with any questions concerning a charge from Wix.Chargebacks for Premium plan paymentsIf you perform a chargeback for a payment made f
- `Disputed` @ Doc 1 / a4bf9c1c / body=3719:
  ute it. This status cannot be changed. Accepted: You received a chargeback and accepted the claim. The funds remain with your customer. Disputed: You received a chargeback and filed a dispute against it. It is now in review by the relevant card or BNPL provider. Lost: The card or BNPL provider have reviewed your dispute and found your evidence insufficient to prove the charge is l
- `Disputed` @ Doc 2 / 2d70240c / body=3785:
  ing: Funds coming into your account for a sale. Refund: Funds leaving your account due to a sale being refunded. Chargeback: A customer has disputed your charge with his card provider or bank. The funds have been returned to the customer's account. Note: Chargebacks are decided by the credit card provider / bank, and not by Wix. Funds Transfer: If your account has a negative balance, W
- `Disputed` @ Doc 3 / 168d1be8 / body=2422:
  r payout. Declined: The transaction has been declined. Refunded: The payment has been refunded to your customer. Chargeback: A customer has disputed your charge with his card provider or bank. The funds have been returned to the customer's account. Learn more about chargebacksNote: Only active statuses appear in the payments list; e.g. if you didn't receive a Chargeback, you won’t see
- `Disputed` @ Doc 6 / 90c0f190 / body=754:
  demand made by a credit card or BNPL provider for a merchant to return funds to a customer when they report a transaction as fraudulent or disputed. Unlike a regular refund request, where it's just between you and your customer, a chargeback also involves banks and payment networks (e.g. Visa, Mastercard, Affirm, etc.). Any chargeback requires an investment of time and resources from
- `Action needed` @ Doc 1 / a4bf9c1c / body=3719:
  oard. Go to your Wix Payments dashboard and see the status next to the relevant payment. The possible chargeback statuses are listed below. Action needed: You received a chargeback and can choose whether to accept it or dispute it. You're still within the timeframe to submit the dispute. Expires in "X" days: You received a chargeback and can choose whether to accept it or dispute it. You h
- `Action needed` @ Doc 2 / 2d70240c / body=3785:
  der has been made without the cardholder’s knowledge or permission. Consider refunding the payment and holding off on fulfilling the order. Action needed: You received a chargeback and can choose whether to accept it or dispute it. You're still within the timeframe to submit the dispute. Expires in "X" days: You received a chargeback and can choose whether to accept it or dispute it. You h
- `Won` @ Doc 1 / a4bf9c1c / body=3719:
  e the charge is legitimate. The funds will remain with the customer, and you will not be able to dispute the decision through Wix Payments. Won: The card or BNPL provider have reviewed your dispute and decided to recognize the payment as a legitimate charge. The funds will return to your Wix Payments account along with the chargeback fee.Note:﻿﻿The Payment ID visible in your payme
- `Won` @ Doc 2 / 2d70240c / body=3785:
  e the charge is legitimate. The funds will remain with the customer, and you will not be able to dispute the decision through Wix Payments. Won: The bank and the credit card issuer have reviewed your dispute and decided to recognize the payment as a legitimate charge. The funds will return to your Wix Payments account along with the chargeback fee.Note:The Payment ID visible in yo
- `Won` @ Doc 3 / 168d1be8 / body=2422:
  s account. Learn more about chargebacksNote: Only active statuses appear in the payments list; e.g. if you didn't receive a Chargeback, you won’t see it in the filter options. Manual (Offline) PaymentsIf you're receiving payments using the manual (offline) method, they will only appear in the payments list if you mark them as paid.See how to mark manual payments as paid: Store ord

## expertwritten-0023
Q: I need to know if more information is required for Wix payment verification status for my individual account.
GOLD: According to your account type, make sure you're providing the requested information correctly:
  
Verification checklist for individual accounts:
* Make sure you've written your personal information correctly:
  - Your first / middle / last name and your date of birth must match those listed in your photo ID. 
  - Double check that you've entered your bank account number(s) correctly. Enter a physical address to verify your account. PO Boxes are not accepted as a valid address. 
  - Upload an address verification document, such as a utility bill, to confirm your address. The document must have been issued within the last 6 months.
* Add your Business Description:
  - Enter your Doing Business As name (The operating name of your business)
  - Use the dropdown menu to select your Business Type
  - Use the text box to add a short description of your products / services
* Upload a color cop

### v4.7
- `Customer Care` @ Doc 1 / 49d9e88f / body=5966:
  d. If 7 business days have already passed and you've verified the information is correct and matches your bank account details, contact Wix Customer Care. We will be happy to investigate this issue further. Business account Make sure you've written your personal and company information correctly. Your first / middle / last name and your date of birth, must match those listed in your p
- `Customer Care` @ Doc 7 / 29e6b7ed / body=928:
  e the toggle next to Wix Point of Sale. Note: If you’re in the United States or Canada, and you don’t see the Point of Sale option, contact Customer Care . (If required) Complete verification as necessary. You can track your verification status from your Wix Payments dashboard. Click Order Hardware under Point of Sale.
- `Customer Care` @ Doc 9 / 1e005944 / body=259:
  n to have one] This is no problem, Wix Payments can still complete the verification process. However, this will need to be handled via our Customer Care team . Please contact us for further assistance.
- `7 business days` @ Doc 1 / 49d9e88f / body=5966:
  ID and a copy of your bank statement. These need to be uploaded to your Wix Payments Dashboard to verify your identity. This may take up to 7 business days. If you do not complete your account setup within 30 days, we will be required to suspend your Wix Payments account. Additionally, if you do not complete the setup within 60 days, any payment processed through Wix Payments will be refunded
- `7 business days` @ Doc 3 / 3b3edb87 / body=1165:
  me, you can accept payments through your site, but you cannot receive payouts to your bank account. The verification process can take up to 7 business days. Once it is complete, you will be able to receive any payouts accumulated during this time.
- `Business Description` @ Doc 1 / 49d9e88f / body=5966:
  fication document, such as a utility bill, to confirm your address. The document must have been issued within the last 6 months. Add your Business Description: Enter your Doing Business As name (The operating name of your business) Use the dropdown menu to select your Business Type Use the text box to add a short description of your products / services Upload a color copy of your photo ID
- `Business Description` @ Doc 2 / 5968b19f / body=5759:
  pired) driver's license, government issued ID card or passport. Address: You need to provide a physical address. PO boxes are not accepted. Business description: Include a brief description of your business, stating the type of products or services you sell and their prices. For more information, see our best practices for merchants. Bank account details: The name of the bank account holder needs
- `Business Description` @ Doc 3 / 3b3edb87 / body=1165:
  ccount. You can go back and update any of your Wix Payments account settings (personal details, business details, bank account information, business description) at any time. [To update your account settings:] Go to Accept Payments in your site's dashboard. Click Manage next to Wix Payments. Click Edit Account Details . Edit the relevant information and click Save . Tip : Use our guidelines for u
- `Business Description` @ Doc 6 / ef612b4f / body=941:
  dual/Sole Proprietorship : Select this option if you are doing business as an individual and fill in your personal details, as well as your business description. Partnership/Ltd/Liability Co./Corporation/NGO : Select this option if you are doing business as a business and fill in both your business information and your personal details. Regional account types : In some countries, other business ty
- `Doing Business As` @ Doc 1 / 49d9e88f / body=5966:
  ill, to confirm your address. The document must have been issued within the last 6 months. Add your Business Description: Enter your Doing Business As name (The operating name of your business) Use the dropdown menu to select your Business Type Use the text box to add a short description of your products / services Upload a color copy of your photo ID and a bank statement to verify you
- `Doing Business As` @ Doc 2 / 5968b19f / body=5759:
  account types Differences between the account types Frequently asked questions (FAQs)Individual accountsChoose this account type if you're doing business as an individual. We recommend this option if you don't have an EIN or a relevant company registration ID. If you're a sole proprietor in the United Kingdom or Italy, read below for regional differences. Payouts are sent to your personal bank
- `Doing Business As` @ Doc 6 / ef612b4f / body=941:
  ick Continue . Click Complete Setup . Select an option under Business Type : Individual/Sole Proprietorship : Select this option if you are doing business as an individual and fill in your personal details, as well as your business description. Partnership/Ltd/Liability Co./Corporation/NGO : Select this option if you are doing business as a business and fill in both your business information an

### v4.8
- `Customer Care` @ Doc 8 / 29e6b7ed / body=1205:
  e the toggle next to Wix Point of Sale. Note: If you’re in the United States or Canada, and you don’t see the Point of Sale option, contact Customer Care. (If required) Complete verification as necessary. You can track your verification status from your Wix Payments dashboard. Click Order Hardware under Point of Sale.
- `Customer Care` @ Doc 10 / 1e005944 / body=259:
  n to have one] This is no problem, Wix Payments can still complete the verification process. However, this will need to be handled via our Customer Care team . Please contact us for further assistance.
- `7 business days` @ Doc 1 / 49d9e88f / body=5465:
  ID and a copy of your bank statement. These need to be uploaded to your Wix Payments Dashboard to verify your identity. This may take up to 7 business days. If you do not complete your account setup within 30 days, we will be required to suspend your Wix Payments account. Additionally, if you do not complete the setup within 60 days, any payment processed through Wix Payments will be refunded
- `7 business days` @ Doc 4 / 3b3edb87 / body=1165:
  me, you can accept payments through your site, but you cannot receive payouts to your bank account. The verification process can take up to 7 business days. Once it is complete, you will be able to receive any payouts accumulated during this time.
- `Business Description` @ Doc 1 / 49d9e88f / body=5465:
  fication document, such as a utility bill, to confirm your address. The document must have been issued within the last 6 months. Add your Business Description: ... Make sure you've written your personal and company information correctly. Your first / middle / last name and your date of birth, must match those listed in your photo ID. Double check that you've entered your bank account nu
- `Business Description` @ Doc 2 / 5968b19f / body=4360:
  pired) driver's license, government issued ID card or passport. Address: You need to provide a physical address. PO boxes are not accepted. Business description: Include a brief description of your business, stating the type of products or services you sell and their prices. For more information, see our best practices for merchants. Bank account details: The name of the bank account holder needs
- `Business Description` @ Doc 4 / 3b3edb87 / body=1165:
  ccount. You can go back and update any of your Wix Payments account settings (personal details, business details, bank account information, business description) at any time. [To update your account settings:] Go to Accept Payments in your site's dashboard. Click Manage next to Wix Payments. Click Edit Account Details . Edit the relevant information and click Save . Tip : Use our guidelines for u
- `Business Description` @ Doc 7 / ef612b4f / body=1613:
  idual/Sole Proprietorship: Select this option if you are doing business as an individual and fill in your personal details, as well as your business description. Partnership/Ltd/Liability Co./Corporation/NGO: Select this option if you are doing business as a business and fill in both your business information and your personal details. Regional account types: In some countries, other business type
- `Doing Business As` @ Doc 1 / 49d9e88f / body=5465:
  k account number(s) correctly. Your company's name and its registration number/tax ID must match the company's registered information. Your Doing Business As name should match what appears on your customers' statements. Enter a physical address to verify your account. PO Boxes are not accepted as a valid address. Upload an address verification document, such as a utility bill, to confirm your a
- `Doing Business As` @ Doc 2 / 5968b19f / body=4360:
  account types Differences between the account types Frequently asked questions (FAQs)Individual accountsChoose this account type if you're doing business as an individual. We recommend this option if you don't have an EIN or a relevant company registration ID. If you're a sole proprietor in the United Kingdom or Italy, read below for regional differences. Payouts are sent to your personal bank
- `Doing Business As` @ Doc 7 / ef612b4f / body=1613:
  k Continue. Click Complete Setup. Select an option under Business Type: Individual/Sole Proprietorship: Select this option if you are doing business as an individual and fill in your personal details, as well as your business description. Partnership/Ltd/Liability Co./Corporation/NGO: Select this option if you are doing business as a business and fill in both your business information and

### v4.9cand
- `Customer Care` @ Doc 1 / 49d9e88f / body=6043:
  ve been issued within the last 6 months. Add your Business Description: ... is correct and matches your bank account details, contact Wix Customer Care. We will be happy to investigate this issue further. Business account Make sure you've written your personal and company information correctly. Your first / middle / last name and your date of birth, must match those listed in your p
- `Customer Care` @ Doc 7 / 29e6b7ed / body=928:
  e the toggle next to Wix Point of Sale. Note: If you’re in the United States or Canada, and you don’t see the Point of Sale option, contact Customer Care . (If required) Complete verification as necessary. You can track your verification status from your Wix Payments dashboard. Click Order Hardware under Point of Sale.
- `Customer Care` @ Doc 9 / 1e005944 / body=259:
  n to have one] This is no problem, Wix Payments can still complete the verification process. However, this will need to be handled via our Customer Care team . Please contact us for further assistance.
- `7 business days` @ Doc 1 / 49d9e88f / body=6043:
  ID and a copy of your bank statement. These need to be uploaded to your Wix Payments Dashboard to verify your identity. This may take up to 7 business days. If you do not complete your account setup within 30 days, we will be required to suspend your Wix Payments account. Additionally, if you do not complete the setup within 60 days, any payment processed through Wix Payments will be refunded
- `7 business days` @ Doc 3 / 3b3edb87 / body=1165:
  me, you can accept payments through your site, but you cannot receive payouts to your bank account. The verification process can take up to 7 business days. Once it is complete, you will be able to receive any payouts accumulated during this time.
- `Business Description` @ Doc 1 / 49d9e88f / body=6043:
  fication document, such as a utility bill, to confirm your address. The document must have been issued within the last 6 months. Add your Business Description: ... is correct and matches your bank account details, contact Wix Customer Care. We will be happy to investigate this issue further. Business account Make sure you've written your personal and company information correctly. Your fir
- `Business Description` @ Doc 2 / 5968b19f / body=5754:
  pired) driver's license, government issued ID card or passport. Address: You need to provide a physical address. PO boxes are not accepted. Business description: Include a brief description of your business, stating the type of products or services you sell and their prices. For more information, see our best practices for merchants. Bank account details: The name of the bank account holder needs
- `Business Description` @ Doc 3 / 3b3edb87 / body=1165:
  ccount. You can go back and update any of your Wix Payments account settings (personal details, business details, bank account information, business description) at any time. [To update your account settings:] Go to Accept Payments in your site's dashboard. Click Manage next to Wix Payments. Click Edit Account Details . Edit the relevant information and click Save . Tip : Use our guidelines for u
- `Business Description` @ Doc 6 / ef612b4f / body=941:
  dual/Sole Proprietorship : Select this option if you are doing business as an individual and fill in your personal details, as well as your business description. Partnership/Ltd/Liability Co./Corporation/NGO : Select this option if you are doing business as a business and fill in both your business information and your personal details. Regional account types : In some countries, other business ty
- `Doing Business As` @ Doc 1 / 49d9e88f / body=6043:
  k account number(s) correctly. Your company's name and its registration number/tax ID must match the company's registered information. Your Doing Business As name should match what appears on your customers' statements. Enter a physical address to verify your account. PO Boxes are not accepted as a valid address. Upload an address verification document, such as a utility bill, to confirm your a
- `Doing Business As` @ Doc 2 / 5968b19f / body=5754:
  account types Differences between the account types Frequently asked questions (FAQs)Individual accountsChoose this account type if you're doing business as an individual. We recommend this option if you don't have an EIN or a relevant company registration ID. If you're a sole proprietor in the United Kingdom or Italy, read below for regional differences. Payouts are sent to your personal bank
- `Doing Business As` @ Doc 6 / ef612b4f / body=941:
  ick Continue . Click Complete Setup . Select an option under Business Type : Individual/Sole Proprietorship : Select this option if you are doing business as an individual and fill in your personal details, as well as your business description. Partnership/Ltd/Liability Co./Corporation/NGO : Select this option if you are doing business as a business and fill in both your business information an

## expertwritten-0180
Q: Im having trouble getting my dynamic list page to show items alphabetically on the published site, even though I have set up the sort conditions in the dataset settings.
GOLD: To ensure your dynamic list page shows items alphabetically on the published site, you need to verify a few things:

1. **Dataset Sort Conditions**: Make sure you have correctly set up the sort conditions in the dataset settings. Go to the dataset settings in your Wix Editor, and ensure that the field you want to sort by is selected, and the order is set to 'A-Z'.

2. **Mirror on Site Feature**: If you have enabled the 'Mirror on Site' feature in your collection view, remember that any sorts added to the dataset will override the order set in the mirrored collection view. Ensure that the dataset sort is correctly configured as it takes precedence.

3. **Dataset Mode**: Ensure your dataset is in 'Read' or 'Read & Write' mode, as 'Write' mode does not allow sorting.

4. **Publishing Changes**: After making changes to the dataset sort conditions, make sure to publish your site to apply thes

### v4.7
- `Read & Write` @ Doc 1 / 76ed3ff1 / body=4036:
  the dataset override the order from your mirrored collection. You can only apply filters and sorts to datasets that are set to the Read or Read & Write mode.In this article, learn more about: Adding filters to datasets to include or exclude items from your live site Adding sort conditions to control the order of items on your live site Frequently asked questions (FAQs)Adding filters to y
- `Write mode` @ Doc 1 / 76ed3ff1 / body=4036:
  taset override the order from your mirrored collection. You can only apply filters and sorts to datasets that are set to the Read or Read & Write mode.In this article, learn more about: Adding filters to datasets to include or exclude items from your live site Adding sort conditions to control the order of items on your live site Frequently asked questions (FAQs)Adding filters to your d
- `Mirror on Site` @ Doc 1 / 76ed3ff1 / body=4036:
  collection items. Filters and sorts you add to the dataset have no effect on how items appear in your collection views. If you enable the "Mirror on Site" feature to use the collection's order on your live site, sorts you add to the dataset override the order from your mirrored collection. You can only apply filters and sorts to datasets that are set to the Read or Read & Write mode.In this
- `Mirror on Site` @ Doc 7 / 163d579a / body=891:
  y were added to the collection, with newer items at the top. You can use the same order in your collection as on your live site by enabling Mirror on Site. If enabled, any sorts you've added to datasets continue to affect the order of items on your live site and override the order of your mirrored collection view.
- `Mirror on Site` @ Doc 9 / 380c5164 / body=985:
  ch connected items display: Tip: Alternatively, you can display items in the same order as they appear in your collection view by enabling 'Mirror on Site' . If you've enabled 'Mirror on Site', you can add sorts to the dataset to override the order used in your collection. Click + Add new sort . Click the Field drop-down and choose the field you want to sort. Click the Order drop-down and ch

### v4.8
- `Write mode` @ Doc 1 / 76ed3ff1 / body=4107:
  r sorting the collection items. Filters and sorts you add to the dataset have no effect on how items appear in your collection views. ... & Write mode.In this article, learn more about: Adding filters to datasets to include or exclude items from your live site Adding sort conditions to control the order of items on your live site Frequently asked questions (FAQs)Adding filters to your d
- `Mirror on Site` @ Doc 1 / 76ed3ff1 / body=4107:
  control the order in which the items appear on your site. Dataset sorts override the order in any collections in which you've enabled the "Mirror on Site" feature. However, dataset sorts do not affect the order in which items appear in your collection views. Wix EditorStudio Editor Go to the relevant page in your editor. Go to the relevant dataset settings: Click CMS on the left. Cli
- `Mirror on Site` @ Doc 7 / 163d579a / body=891:
  y were added to the collection, with newer items at the top. You can use the same order in your collection as on your live site by enabling Mirror on Site. If enabled, any sorts you've added to datasets continue to affect the order of items on your live site and override the order of your mirrored collection view.
- `Mirror on Site` @ Doc 9 / 380c5164 / body=985:
  ch connected items display: Tip: Alternatively, you can display items in the same order as they appear in your collection view by enabling 'Mirror on Site' . If you've enabled 'Mirror on Site', you can add sorts to the dataset to override the order used in your collection. Click + Add new sort . Click the Field drop-down and choose the field you want to sort. Click the Order drop-down and ch

### v4.9cand
- `Write mode` @ Doc 1 / 76ed3ff1 / body=4107:
  r sorting the collection items. Filters and sorts you add to the dataset have no effect on how items appear in your collection views. ... & Write mode.In this article, learn more about: Adding filters to datasets to include or exclude items from your live site Adding sort conditions to control the order of items on your live site Frequently asked questions (FAQs)Adding filters to your d
- `Mirror on Site` @ Doc 1 / 76ed3ff1 / body=4107:
  control the order in which the items appear on your site. Dataset sorts override the order in any collections in which you've enabled the "Mirror on Site" feature. However, dataset sorts do not affect the order in which items appear in your collection views. Wix EditorStudio Editor Go to the relevant page in your editor. Go to the relevant dataset settings: Click CMS on the left. Cli
- `Mirror on Site` @ Doc 7 / 163d579a / body=891:
  y were added to the collection, with newer items at the top. You can use the same order in your collection as on your live site by enabling Mirror on Site. If enabled, any sorts you've added to datasets continue to affect the order of items on your live site and override the order of your mirrored collection view.
- `Mirror on Site` @ Doc 9 / 380c5164 / body=985:
  ch connected items display: Tip: Alternatively, you can display items in the same order as they appear in your collection view by enabling 'Mirror on Site' . If you've enabled 'Mirror on Site', you can add sorts to the dataset to override the order used in your collection. Click + Add new sort . Click the Field drop-down and choose the field you want to sort. Click the Order drop-down and ch

