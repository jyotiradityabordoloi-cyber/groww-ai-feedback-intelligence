# Sample outputs (real run, Groq)

Generated on 2026-12-01 from `data/sample_reviews.csv`: **1,000 real Google Play reviews** of
`com.nextbillion.groww` (country `in`, language `en`) dated 2026-11-20 – 2026-11-29 (the newest 1,000
in the window). Run ID `run_20261201_185505_be05ab`.

- Embeddings: `sentence-transformers:sentence-transformers/all-MiniLM-L6-v2`; clustering: k=4, silhouette 0.1171
- Generators: pulse `groq:openai/gpt-oss-120b`, fee explainer `deterministic-extract (LLM fallback)`
- Counts, theme membership, quotes and fee evidence are computed by code; Groq writes names and prose,
  which is then validated (theme IDs, cited sources, numbers present in the official text).
- Validation: passed · pulse 249 words

## Themes (analytical priority score, not business impact)

| Rank | Theme | Reviews | Priority |
|---|---|---|---|
| 1 | Money deduction and high charges complaints | 98 (9.8%) | 71.4 |
| 2 | Easy user‑friendly investment app feedback | 92 (9.2%) | 59.2 |
| 3 | Easy-to-use platform feedback | 59 (5.9%) | 40.9 |
| 4 | User experience and feature requests | 41 (4.1%) | 32.8 |

## Weekly Product Pulse

```text
WEEKLY PRODUCT PULSE

Reporting Period: 2026-09-09 – 2026-12-01
Reviews analysed: 1000, dated 2026-11-20 – 2026-11-29.

1. Summary of Top Themes
- Money deduction and high charges complaints — 98 reviews (9.8%): Customers report unexpected fees, missing deposits, and high brokerage charges, often without prior notice.
- Easy user‑friendly investment app feedback — 92 reviews (9.2%): Users highlight the app’s simplicity, friendly interface, and smooth investing experience across products.
- Easy-to-use platform feedback — 59 reviews (5.9%): Feedback emphasizes the platform’s easy navigation, clear understanding for beginners, and quick transaction execution.

2. Supporting Customer Quotes
- "lots of issues with this broker. not able to close f&O trade in last minute. and next day is expiry" (★1, 2026-11-21, ID f79f3fbc-4702-4728-b364-245b4118c6a8)
- "best apps for investment, & easy to use tha app" (★5, 2026-11-21, ID d0107ca5-0e76-4667-bbd5-e9f4a70f564a)
- "Very good and easy to understand and invest in market" (★5, 2026-11-28, ID a7d32548-af68-4fad-8f35-edc2ab2330ca)

3. Key Observation
- Main pain point: Unexpected fees and high brokerage charges are the dominant negative issue, causing customer dissatisfaction and trust concerns.
- Emerging trend: Positive sentiment around ease-of-use is growing, with higher recent share for simplicity-focused themes.

4. Recommended Product Actions (suggestions, linked to themes)
- [Money deduction and high charges complaints] Review and clarify fee structures; provide advance notifications for any charge changes to reduce surprise deductions.
- [Easy user‑friendly investment app feedback] Maintain and promote the intuitive UI; expand educational resources to reinforce the friendly user experience.
- [Easy-to-use platform feedback] Enhance onboarding tutorials and streamline transaction flows to further support new investors' ease of use.
```

## Customer support fee explanation

Fee issue evidence: 12 independent reviews (confidence 0.7, heuristic); review IDs:
`fec3d1fa-72d1-4327-bb1e-77047e0834af`, `42688f69-3f09-4d54-8714-60cec96d4ad2`, `3f53ca61-dd84-4dda-8cb2-2d32865e0917`, `80f96f1d-ac0d-434e-8e50-3328ea8dd507`, `c7734fa1-7358-42c5-a1c3-2b26d6d023bc`, `9b1fbb4e-e5d3-4bc9-99ce-8ea7bc7be8d8`, `27347382-10be-4331-9ece-32c3e6160d00`, `df3865ee-4a25-48e8-b466-2329f7bad3e7`, `0b6eb09a-28a2-4474-b978-6690e1ce1341`, `e0b0d593-1498-42af-a984-df41824ac5dd`, `3f2684ca-6c21-487c-b3e8-94c4c4799cec`, `977ac19c-b8a7-4709-aef3-4c0c059210e9`

```text
CUSTOMER SUPPORT FEE EXPLANATION

Understanding Overall trading charges (hidden / unexplained charges) on Groww

Identified Fee: Overall trading charges (hidden / unexplained charges)

Why customers are confused:
Customers repeatedly report encountering unexpectedly high or hidden trading fees, describing them as excessive and not clearly disclosed.

Fee Explanation:
- Official page states: “UPI Mandate balance charges: Equity brokerage for those using UPI Mandate balance is 1% of the order value, no maximum cap.” [1]
- Official page states: “Equity Brokerage: ₹20; 0.1% per executed order; whichever is lower, minimum ₹5” [1]
- Official page states: “18% GST: On Brokerage, DP charges, Exchange Transaction charges, IPFT, SEBI Turnover charges, Delayed payment charges, DDPI charges, KYC modification request charges, API charges and Auto Square-Off charges” [1]
- Official page states: “Buyback charges: Brokerage - ₹20 per executed transaction  |  DP charges - ₹20 per company, ₹0 < 100 debit value” [1]
- Official page states: “STT (Securities Transaction Tax): Delivery: 0.1% (on buy & sell); Intraday: 0.025% (on sell)” [1]
- Official page states: “It is an online tool that brokers and other investment platforms provide at the disposal of traders to facilitate brokerage calculation in advance of carrying out a trade. However, a brokerage calculator is not merely limited to calculating brokerage. It also calculates stamp duty charges, transaction fees, SEBI turnover fee, GST, and Securities Transaction Tax (STT).” [2]

Official Sources:
1. Brokerage Charges & Pricing | Groww — https://groww.in/pricing
2. Brokerage Calculator - Calculate and Compare Brokerage Charges Online — https://groww.in/calculators/brokerage-calculator

Last checked: 2026-12-01
```
