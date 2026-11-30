# Marketing Agent v2 — input contract

Pass one UTF-8 JSON object to `--input`. All monetary values must use one consistent currency and all revenue/spend must use the same accounting basis. Do not mix currencies.

```json
{
  "customers": [
    {"customer_id":"C001","region":"Tehran","industry":"wholesale","first_purchase":"2026-01-10","channel":"referral"}
  ],
  "orders": [
    {"order_id":"O001","customer_id":"C001","date":"2026-02-01","amount":1250000}
  ],
  "markets": [
    {"region":"Tehran","industry":"wholesale","market_size":1000,"growth_pct":5,"competition":0.4}
  ],
  "channel_spend": [
    {"month":"2026-02","channel":"referral","spend":100000,"leads":10,"new_customers":2}
  ],
  "settings": {
    "as_of":"2026-02-28",
    "monthly_budget":1000000,
    "gross_margin_pct":25,
    "target_ltv_cac":3,
    "max_payback_months":12,
    "retention_cost_per_customer":0,
    "winback_save_rate":0.1,
    "minimum_new_customers_for_decision":5
  }
}
```

## Field rules
- `customers`: unique customer IDs, first purchase date, region, industry, and acquisition channel.
- `orders`: unique order IDs, known customer IDs, ISO dates no later than `as_of`, non-negative amounts.
- `markets`: unique region/industry pairs; market_size must be positive, growth_pct non-negative, competition in [0,1]. Market size is a relative input unless its unit and source are documented externally.
- `channel_spend`: one row per month/channel; month is YYYY-MM; leads and new_customers are non-negative integers; new_customers cannot exceed leads.
- `settings`: one consistent currency; target and payback thresholds must be positive; gross margin and win-back rate in [0,100] and [0,1] respectively.

The engine is deterministic and does not call an LLM, advertising platform, CRM, or external service. It does not launch campaigns, contact customers, authorize budget, or commit spend. A channel with fewer than the configured minimum acquired customers is marked `INSUFFICIENT_EVIDENCE`, not SCALE. Missing retention evidence makes CLV unavailable rather than inventing a lifetime.
