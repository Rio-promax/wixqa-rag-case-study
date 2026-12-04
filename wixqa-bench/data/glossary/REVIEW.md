# 术语表抽检：第 4 步

源：`data/glossary/typed.jsonl`，共 3835 条。
规则见 `src/build_glossary.py` 顶部注释；准入 7 条硬规则在 `RULES`/常量里。

## 分层

| 层 | 条数 | 判据 | 用途 |
|---|---:|---|---|
| core | 366 | 标题出现≥3 次，或冒号前缀 | 约束补词、产品线检测 |
| extended | 627 | 标题≥1 且 DF≥5，或 DF≥5 | 词典兜底扩展 |
| longtail | 2842 | DF 2–4 | 只做匹配，不进 prompt |

## 类型 × 层

| 类型 | core | extended | longtail |
|---|---:|---:|---:|
| product_line | 85 | 0 | 0 |
| feature | 31 | 151 | 500 |
| third_party | 23 | 27 | 131 |
| error | 3 | 1 | 1 |
| version | 0 | 0 | 0 |
| term | 224 | 448 | 2210 |

## core 全表（需人工过一遍）

### product_line（85）

| canonical | 标题次数 | DF | 产品线 | 别名 |
|---|---:|---:|---|---|
| Studio Editor | 165 | 297 | Studio Editor |  |
| Wix Restaurants | 136 | 190 | Wix Restaurants | Wix Restaurant |
| Wix Blog | 129 | 229 | Wix Blog |  |
| CMS | 129 | 129 | CMS |  |
| Editor X | 126 | 126 | Editor X |  |
| Wix Events | 117 | 191 | Wix Events | Wix Event |
| Wix Hotels | 95 | 127 | Wix Hotels | Wix Hotel |
| Wix Video | 93 | 133 | Wix Video | Wix Videos |
| ADI | 91 | 91 | ADI |  |
| Wix Retail POS | 83 | 103 | Wix Retail POS |  |
| Wix Studio | 82 | 265 | Wix Studio |  |
| Wix Multilingual | 74 | 121 | Wix Multilingual |  |
| Wix Photo Albums | 74 | 78 | Wix Photo Albums | Wix Photo Album |
| Wix Pro Gallery | 73 | 95 | Wix Pro Gallery |  |
| Wix Payments | 72 | 282 | Wix Payments | Wix Payment |
| Email Marketing | 72 | 96 | Email Marketing |  |
| Wix Forms | 71 | 114 | Wix Forms | Wix Form |
| Pricing Plans | 61 | 247 | Pricing Plans | Pricing Plan |
| Wix Forum | 59 | 86 | Wix Forum |  |
| Site Members | 59 | 72 | Site Members | Site Member |
| Online Programs | 55 | 74 | Online Programs | Online Program |
| Wix Media | 48 | 51 | Wix Media |  |
| Branded App | 47 | 60 | Branded App | Branded Apps |
| Wix App | 46 | 63 | Wix App | Wix Apps |
| Wix Blocks | 44 | 57 | Wix Blocks |  |
| Wix Member Apps | 44 | 46 | Wix Member Apps |  |
| Wix Logo | 42 | 49 | Wix Logo |  |
| Wix Analytics | 38 | 64 | Wix Analytics |  |
| Wix Music | 38 | 54 | Wix Music |  |
| Wix Invoices | 36 | 54 | Wix Invoices | Wix Invoice |
| Third-Party App | 36 | 36 | Third-Party App | Third Party App, Third-Party Apps |
| Wix Groups | 33 | 44 | Wix Groups | Wix Group |
| Accessibility | 29 | 29 | Accessibility |  |
| Wix Logo Maker | 27 | 57 | Wix Logo Maker |  |
| Wix Mobile POS | 26 | 37 | Wix Mobile POS |  |
| Wix Automations | 25 | 81 | Wix Automations |  |
| Wix Loyalty Program | 25 | 36 | Wix Loyalty Program |  |
| Wix Inbox | 24 | 55 | Wix Inbox |  |
| Wix Chat | 22 | 71 | Wix Chat |  |
| Business Phone Number | 21 | 31 | Business Phone Number |  |
| Loyalty Program | 20 | 24 | Loyalty Program |  |
| Wix Portfolio | 19 | 27 | Wix Portfolio |  |
| Single Video Player | 17 | 27 | Single Video Player | Single Video Players |
| Wix FAQ App | 17 | 18 | Wix FAQ App |  |
| Business Email | 15 | 36 | Business Email | Business Emails |
| Wix Contacts | 15 | 26 | Wix Contacts |  |
| Wix Art Store | 14 | 21 | Wix Art Store |  |
| Spaces App | 13 | 19 | Spaces App |  |
| Site Performance | 13 | 13 | Site Performance |  |
| Wix Stores POS | 13 | 13 | Wix Stores POS |  |
| Accepting Payments | 12 | 15 | Accepting Payments | Accepting Payment |
| Hopp by Wix | 12 | 12 | Hopp by Wix |  |
| Wix Bookings POS | 12 | 12 | Wix Bookings POS |  |
| Product Page | 11 | 53 | Product Page | Product Pages |
| Wix SEO Setup Checklist | 11 | 26 | Wix SEO Setup Checklist |  |
| Wix Online Programs | 11 | 18 | Wix Online Programs |  |
| Dayful by Wix | 11 | 11 | Dayful by Wix |  |
| Wix Price Quotes | 9 | 10 | Wix Price Quotes |  |
| Wix Mobile Apps | 9 | 9 | Wix Mobile Apps | Wix Mobile App |
| Wix Studio App | 9 | 9 | Wix Studio App |  |
| Wix Photo Albums Store | 8 | 18 | Wix Photo Albums Store |  |
| Wix Referral Program | 8 | 10 | Wix Referral Program |  |
| Social Media Marketing | 8 | 9 | Social Media Marketing |  |
| Roles & Permissions | 7 | 7 | Roles & Permissions |  |
| Wix Studio FAQs | 7 | 7 | Wix Studio FAQs |  |
| Fit by Wix | 6 | 6 | Fit by Wix |  |
| Music Apps | 6 | 6 | Music Apps |  |
| The New Automation Builder | 6 | 6 | The New Automation Builder |  |
| Workflows | 6 | 6 | Workflows |  |
| Wix SMS | 5 | 10 | Wix SMS |  |
| Ascend by Wix | 5 | 5 | Ascend by Wix |  |
| Troubleshooting | 5 | 5 | Troubleshooting |  |
| Wix Events POS | 5 | 5 | Wix Events POS |  |
| Wix Donations | 4 | 15 | Wix Donations |  |
| Desktop POS Solutions | 4 | 4 | Desktop POS Solutions |  |
| SSO | 4 | 4 | SSO |  |
| Wix Audio Player | 3 | 9 | Wix Audio Player |  |
| Wix Site Inspection | 3 | 8 | Wix Site Inspection |  |
| Wix Channels | 3 | 5 | Wix Channels |  |
| Apps Made by Wix | 3 | 3 | Apps Made by Wix |  |
| Wix Pay Links | 3 | 3 | Wix Pay Links |  |
| Wix Proposals | 3 | 3 | Wix Proposals |  |
| Product Widget | 2 | 6 | Product Widget |  |
| Wix Podcast Player | 2 | 6 | Wix Podcast Player |  |
| Domain Status | 1 | 4 | Domain Status |  |

### feature（31）

| canonical | 标题次数 | DF | 产品线 | 别名 |
|---|---:|---:|---|---|
| SEO Settings | 13 | 50 |  | SEO Setting |
| Wix Video Player | 12 | 16 | Wix Video |  |
| Wix Analytics Reports | 11 | 16 | Wix Analytics | Wix Analytics Report |
| Allowing Members | 10 | 10 |  |  |
| Wix Music Player | 9 | 15 | Wix Music |  |
| Wix Email Marketing | 8 | 63 | Email Marketing |  |
| Wix Payments Account | 7 | 7 | Wix Payments | Wix Payments Accounts |
| Adding Media | 6 | 6 |  |  |
| Wix App Market | 5 | 192 | Wix App |  |
| Photo Studio | 5 | 24 |  |  |
| Wix Stores Product | 5 | 9 | Wix Stores | Wix Stores Products |
| Troubleshooting Issues | 5 | 5 | Troubleshooting |  |
| Wix Restaurants Orders | 4 | 159 | Wix Restaurants |  |
| Wix Photo Studio | 4 | 38 |  |  |
| Wix Pricing Plans | 4 | 28 | Pricing Plans |  |
| Accessibility Wizard | 4 | 22 | Accessibility |  |
| Wix Media Manager | 4 | 17 | Wix Media |  |
| Wix Video Maker | 4 | 10 | Wix Video |  |
| Displaying Your Wix Stores | 4 | 5 | Wix Stores |  |
| Understanding Wix Analytics Reports | 4 | 4 | Wix Analytics |  |
| Wix Restaurants Menus | 3 | 29 | Wix Restaurants |  |
| Mobile Editor | 3 | 9 |  |  |
| New Wix Forms | 3 | 9 | Wix Forms |  |
| Using Wix Multilingual | 3 | 6 | Wix Multilingual |  |
| Recurring Invoices | 3 | 5 |  |  |
| Uploading Media | 3 | 4 |  |  |
| Creating Invoices | 3 | 3 |  |  |
| General Troubleshooting | 3 | 3 | Troubleshooting |  |
| Integrating Wix Restaurants | 3 | 3 | Wix Restaurants |  |
| Managing Your Loyalty Program | 3 | 3 | Loyalty Program |  |
| Wix App Calendar | 3 | 3 | Wix App |  |

### third_party（23）

| canonical | 标题次数 | DF | 产品线 | 别名 |
|---|---:|---:|---|---|
| Google Workspace | 55 | 80 | Google Workspace |  |
| Facebook Ads | 43 | 58 | Facebook Ads |  |
| Google Ads | 22 | 39 | Google Ads |  |
| Google Search Console | 19 | 54 | Google Search Console |  |
| Google Analytics | 15 | 48 |  |  |
| Instagram Feed | 14 | 16 |  |  |
| Google Ads with Wix | 11 | 11 | Google Ads with Wix |  |
| Google Maps | 8 | 25 |  | Google Map |
| Google AdSense | 7 | 14 |  |  |
| Google Merchant Solutions | 7 | 10 |  |  |
| Google Tag Manager | 6 | 16 |  |  |
| Google Sheets | 5 | 28 |  | Google Sheet |
| Google Pay | 4 | 20 |  |  |
| Square POS | 4 | 11 |  |  |
| Facebook Like | 4 | 9 |  |  |
| Instagram Ads | 4 | 8 |  |  |
| Facebook & Instagram Ads | 4 | 4 | Facebook & Instagram Ads |  |
| Google Event Calendar | 4 | 4 |  |  |
| Through Stripe | 4 | 4 |  |  |
| Google Business Profile | 3 | 9 |  | Google Business Profiles |
| Using Google Analytics | 3 | 5 |  |  |
| Using PayPal | 3 | 5 |  |  |
| Google Event Calendar App | 3 | 3 |  |  |

### error（3）

| canonical | 标题次数 | DF | 产品线 | 别名 |
|---|---:|---:|---|---|
| Live Site Error | 5 | 5 |  |  |
| Google Workspace Error Message | 4 | 4 |  |  |
| Error Message | 3 | 5 |  |  |

### term（224）

| canonical | 标题次数 | DF | 产品线 | 别名 |
|---|---:|---:|---|---|
| Pro Gallery | 63 | 96 |  |  |
| Photo Albums | 43 | 45 |  | Photo Album |
| Party App | 37 | 37 |  | Party Apps |
| Retail POS | 30 | 38 |  |  |
| Payment Method | 30 | 33 |  | Payment Methods |
| Members Area | 22 | 124 |  |  |
| Includes Workaround | 22 | 22 |  |  |
| File Share | 20 | 27 |  |  |
| Allowing Customers | 20 | 20 |  |  |
| Media Manager | 18 | 184 |  |  |
| Price Quotes | 18 | 20 |  | Price Quote |
| Logo Maker | 17 | 28 |  |  |
| Wix Store | 16 | 28 |  |  |
| Wix Site | 15 | 22 |  | Wix Sites |
| Wix FAQ | 15 | 18 |  | Wix FAQs |
| Allowing Clients | 15 | 15 |  |  |
| Shared Gallery | 13 | 15 |  |  |
| SEO Setup Checklist | 12 | 29 |  |  |
| Wix Account | 12 | 29 |  |  |
| Mobile POS | 12 | 28 |  |  |
| Art Store | 12 | 16 |  |  |
| Payment Provider | 12 | 13 |  |  |
| Wix Marketplace | 11 | 47 |  |  |
| Expand Mode | 11 | 29 |  |  |
| Wix SEO Setup | 11 | 29 |  |  |
| Blog Post | 11 | 19 |  | Blog Posts |
| Gift Card | 11 | 14 |  | Gift Cards |
| One Site | 11 | 11 |  |  |
| Table Reservations | 10 | 17 |  |  |
| Site Search | 10 | 13 |  |  |
| Wix Gift Cards | 9 | 15 |  | Wix Gift Card |
| Wix Services | 9 | 11 |  |  |
| Allowing Visitors | 9 | 9 |  |  |
| Importing Blog Posts | 9 | 9 |  |  |
| Mobile App | 8 | 30 |  | Mobile Apps |
| Displaying Collection Content | 8 | 8 |  |  |
| Table Master | 8 | 8 |  |  |
| Thank You Page | 7 | 14 |  |  |
| DoorDash Drive | 7 | 10 |  |  |
| Adding Alt Text | 7 | 7 |  |  |
| Verifying Your Site | 7 | 7 |  |  |
| Wix Customer Care | 6 | 108 |  |  |
| Video Library | 6 | 42 |  |  |
| Thank You | 6 | 35 |  | Thank-you |
| Wix Table Reservations | 6 | 30 |  |  |
| Channel Manager | 6 | 22 |  |  |
| Wix Site Search | 6 | 18 |  |  |
| Cover Image | 6 | 16 |  |  |
| Site Styles | 6 | 16 |  |  |
| Video Player | 6 | 10 |  |  |
| Dynamic Page | 6 | 8 |  | Dynamic Pages |
| Photo Albums Store | 6 | 8 |  |  |
| Card Reader | 6 | 7 |  |  |
| Wix Reviews | 6 | 7 |  |  |
| Wix Shared Gallery | 6 | 7 |  |  |
| About VAT | 6 | 6 |  |  |
| Assigning Loyalty Points | 6 | 6 |  |  |
| Customizing Your App | 6 | 6 |  |  |
| Inviting People | 6 | 6 |  |  |
| Mobile Point | 6 | 6 |  |  |
| Pickup Points | 6 | 6 |  |  |
| Booking Calendar | 5 | 75 |  |  |
| Product Gallery | 5 | 32 |  |  |
| Translation Manager | 5 | 29 |  |  |
| Event Details | 5 | 21 |  |  |
| Online Orders | 5 | 17 |  |  |
| About | 5 | 15 |  |  |
| Wix File Share | 5 | 15 |  |  |
| Meta Pixel | 5 | 10 |  |  |
| Best Practices | 5 | 8 |  |  |
| Mobile View | 5 | 8 |  |  |
| PDF Viewer | 5 | 7 |  |  |
| SEO Assistant | 5 | 7 |  |  |
| Microsoft Office | 5 | 6 |  |  |
| Wix Domain | 5 | 6 |  |  |
| Adding Videos | 5 | 5 |  |  |
| Changing Your Currency | 5 | 5 |  |  |
| Changing Your Site | 5 | 5 |  |  |
| Cookie Alert | 5 | 5 |  |  |
| Customizing Your Site | 5 | 5 |  |  |
| Managing Your Site | 5 | 5 |  |  |
| Recommended Apps | 5 | 5 |  |  |
| Search Console | 5 | 5 |  |  |
| Search Engines | 5 | 5 |  |  |
| Test Site | 5 | 5 |  | Test Sites |
| Wix File Share App | 5 | 5 |  |  |
| App Market | 4 | 54 |  |  |
| Premium Plan | 4 | 40 |  | Premium Plans |
| Cart Page | 4 | 30 |  |  |
| Wix Premium | 4 | 29 |  |  |
| Wix Restaurant Orders | 4 | 24 |  |  |
| Rich Content | 4 | 18 |  |  |
| Wix URL | 4 | 17 |  | Wix URLs |
| Different Site | 4 | 16 |  |  |
| Booking Form | 4 | 15 |  |  |
| Post Page | 4 | 13 |  |  |
| Service Page | 4 | 12 |  |  |
| Alt Text | 4 | 11 |  |  |
| Page Background | 4 | 11 |  |  |
| Quick Action Bar | 4 | 10 |  |  |
| Video Conferencing | 4 | 10 |  |  |
| Site Menu | 4 | 9 |  |  |
| Custom Templates | 4 | 8 |  |  |
| Social Posts | 4 | 8 |  | Social Post |
| Registration Form | 4 | 7 |  |  |
| Weekly Timetable | 4 | 7 |  |  |
| Email Campaign | 4 | 6 |  | Email Campaigns |
| Wix Monetize | 4 | 6 |  |  |
| About Wix | 4 | 5 |  |  |
| Adding Images | 4 | 5 |  |  |
| Email Address | 4 | 5 |  |  |
| Language Menu | 4 | 5 |  |  |
| Adding Filters | 4 | 4 |  |  |
| Adding Links | 4 | 4 |  |  |
| Adding More | 4 | 4 |  |  |
| Adding Notes | 4 | 4 |  |  |
| Adding Tags | 4 | 4 |  |  |
| Adding Tax | 4 | 4 |  |  |
| Additional Customization Options | 4 | 4 |  |  |
| Allowing Guests | 4 | 4 |  |  |
| Automatically Creating | 4 | 4 |  |  |
| Charging Clients | 4 | 4 |  |  |
| Creating Coupons | 4 | 4 |  |  |
| Editing Your Site | 4 | 4 |  |  |
| Live Site | 4 | 4 |  |  |
| Referral Program | 4 | 4 |  |  |
| Search Box | 4 | 4 |  |  |
| Section Grid | 4 | 4 |  |  |
| Selling Products | 4 | 4 |  |  |
| Customer Care | 3 | 63 |  |  |
| United States | 3 | 45 |  |  |
| Apple Pay | 3 | 40 |  |  |
| Privacy Policy | 3 | 40 |  |  |
| Site Files | 3 | 36 |  |  |
| New Automation | 3 | 33 |  |  |
| Marketing Integrations | 3 | 25 |  |  |
| Category Page | 3 | 24 |  |  |
| Store Products | 3 | 22 |  |  |
| Cookie Banner | 3 | 18 |  |  |
| Login Bar | 3 | 16 |  |  |
| Out of Stock | 3 | 15 |  |  |
| Custom Code | 3 | 14 |  |  |
| Post List | 3 | 14 |  |  |
| Wix Member | 3 | 12 |  | Wix Members |
| Focal Point | 3 | 11 |  |  |
| Background Color | 3 | 10 |  |  |
| Member Page | 3 | 10 |  | Member Pages |
| Online Ordering | 3 | 10 |  |  |
| Restaurant Orders | 3 | 10 |  |  |
| Search Results | 3 | 10 |  |  |
| Single Sign | 3 | 9 |  |  |
| Booking List | 3 | 8 |  |  |
| Getting Started | 3 | 8 |  |  |
| Upload Button | 3 | 8 |  |  |
| Automatic Discounts | 3 | 7 |  |  |
| Program List | 3 | 7 |  |  |
| Right Click Protect | 3 | 7 |  |  |
| Social Bar | 3 | 6 |  |  |
| Wix Booking | 3 | 6 |  |  |
| Wix Premium Plan | 3 | 6 |  |  |
| Dark Mode | 3 | 5 |  |  |
| Preparing Your Wix Site | 3 | 5 |  |  |
| Shape Dividers | 3 | 5 |  |  |
| Step Verification | 3 | 5 |  |  |
| Wix CLI | 3 | 5 |  |  |
| Adding Elements | 3 | 4 |  |  |
| Confirmation Email | 3 | 4 |  |  |
| Global Section | 3 | 4 |  | Global Sections |
| Live Stream | 3 | 4 |  |  |
| Member Apps | 3 | 4 |  | Member App |
| Mobile Menu | 3 | 4 |  |  |
| PDF Viewer App | 3 | 4 |  |  |
| Purchase Orders | 3 | 4 |  |  |
| Refund Policy | 3 | 4 |  |  |
| Site Inspection | 3 | 4 |  |  |
| Wix Live | 3 | 4 |  |  |
| Wix Menus | 3 | 4 |  |  |
| Accepting Coupons | 3 | 3 |  |  |
| Adding Captions | 3 | 3 |  |  |
| Adding Hashtags | 3 | 3 |  |  |
| Additional Languages | 3 | 3 |  |  |
| Allowing Collaborators | 3 | 3 |  |  |
| Allowing Fans | 3 | 3 |  |  |
| Another Wix Account | 3 | 3 |  |  |
| Apps Made | 3 | 3 |  |  |
| Changing Your Page URL | 3 | 3 |  |  |
| Connecting Pay | 3 | 3 |  |  |
| Creating Automations | 3 | 3 |  |  |
| Creating Coupons Using | 3 | 3 |  |  |
| Creating Folders | 3 | 3 |  |  |
| Custom Element | 3 | 3 |  | Custom Elements |
| Customizing Text | 3 | 3 |  |  |
| Customizing Your Gallery | 3 | 3 |  |  |
| Email Address Notifications Are | 3 | 3 |  |  |
| Existing Site | 3 | 3 |  |  |
| Hotel Availability Calendar | 3 | 3 |  |  |
| Keyboard Shortcuts | 3 | 3 |  |  |
| Live Streaming | 3 | 3 |  |  |
| Longer Available | 3 | 3 |  |  |
| Lottie Animation | 3 | 3 |  |  |
| New Automation Builder | 3 | 3 |  |  |
| Offering Delivery | 3 | 3 |  |  |
| Offering Gift Cards | 3 | 3 |  |  |
| Optimizing Your Site | 3 | 3 |  |  |
| Page Menus | 3 | 3 |  | Page Menu |
| Password Protecting | 3 | 3 |  |  |
| Password Window | 3 | 3 |  |  |
| Printing Receipts | 3 | 3 |  |  |
| Product Categories | 3 | 3 |  |  |
| Redeeming Loyalty Points | 3 | 3 |  |  |
| Renewal Date | 3 | 3 |  |  |
| Right Click Protect App | 3 | 3 |  |  |
| Sending Automated Emails | 3 | 3 |  |  |
| Sending Data | 3 | 3 |  |  |
| Service Appointments | 3 | 3 |  |  |
| Top Button | 3 | 3 |  |  |
| Turning Off Auto Renewal | 3 | 3 |  |  |
| Uploading Photos | 3 | 3 |  |  |
| Uploading Your Own Fonts | 3 | 3 |  |  |
| Using Member Badges | 3 | 3 |  |  |
| Using Multi | 3 | 3 |  |  |
| Verifying Your Domain | 3 | 3 |  |  |
| Wix AI Site | 3 | 3 |  |  |
| Yandex Metrica | 3 | 3 |  |  |

## extended 抽样 40

- Business Info（t2 / df56 / term）
- Cart Icon（t2 / df11 / term）
- Wix Business Phone（t2 / df8 / term）
- Wix Video Library（t2 / df6 / feature）
- Accept Payments（t1 / df192 / feature）
- Wix CMS（t1 / df16 / feature）
- Member Menu（t1 / df10 / term）
- Text Receipt（t1 / df9 / term）
- Velo API（t1 / df8 / term）
- Vector Art（t1 / df7 / term）
- Partner Dashboard（t1 / df6 / feature）
- Lei Geral（t1 / df5 / term）
- Shop（t1 / df5 / term）
- Wix App Wix Bookings（t0 / df47 / feature）
- Account Settings（t0 / df26 / feature）
- Wix App Wix Stores（t0 / df19 / feature）
- Wix Music Wix（t0 / df16 / feature）
- With Wix（t0 / df14 / term）
- Wix App Important（t0 / df12 / feature）
- All Products（t0 / df10 / term）
- Under Connections（t0 / df10 / term）
- Events Details（t0 / df9 / term）
- Wix App Email Marketing（t0 / df9 / feature）
- Domain Name System（t0 / df8 / term）
- Under What（t0 / df8 / term）
- Display Settings（t0 / df7 / feature）
- Mobile POS Currently（t0 / df7 / term）
- Team Management（t0 / df7 / term）
- Wix SEO Learning Hub（t0 / df7 / term）
- Contact Us（t0 / df6 / term）
- Junior Suite（t0 / df6 / term）
- Payment Provider Connecting PayU（t0 / df6 / term）
- The Maximum（t0 / df6 / term）
- Wix Marketplace Wix Studio（t0 / df6 / feature）
- Bookings Staff Member（t0 / df5 / term）
- Event Name（t0 / df5 / term）
- Internet Service Providers（t0 / df5 / term）
- Mobile Wix Editor（t0 / df5 / feature）
- Referenced Collection（t0 / df5 / term）
- Switch Page（t0 / df5 / term）

## longtail 抽样 30

- Back（df4）
- Attaching Elements（df2）
- Importing Reviews（df2）
- Stores Webinar（df2）
- Advanced CSS（df3）
- Wix Analytics Email（df3）
- Monthly Subscription（df2）
- Wix Bookings App（df2）
- Full Screen（df4）
- These CAPTCHAs（df4）
- Asked Questions（df3）
- Fixed Order（df3）
- Next Step（df3）
- Single Info（df3）
- Web Designer（df3）
- Alcoholic Beverages（df2）
- Business Standard（df2）
- Convenience Store Payment（df2）
- Editor XWhen（df2）
- Full Name（df2）
- Index Status（df2）
- Measure Customer（df2）
- New Window（df2）
- Payment Method Connecting（df2）
- Read（df2）
- Service Page Wix Bookings（df2）
- Table CMS（df2）
- The SEO（df2）
- Vacation Mode Currently（df2）
- Wix Customer Care Sending（df2）

## 已知噪声模式（待第 5 步处理）

- `Includes Workaround` 类：Wix 标题模板残留，不是术语
- `Allowing Visitors` / `Using Member Badges`：标题里的动作描述，对检索有用但不是术语，建议保留但标 type=title_phrase
- `Using Multi` / `Sending Data`：截断或过泛，应删
- `Wix Store` vs `Wix Stores`、`Wix FAQ` vs `Wix FAQ App`：应合并为别名组