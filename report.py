from __future__ import annotations
import math
from .models import MarketingReport

V = {"SCALE": "🟢 SCALE", "MAINTAIN": "🟡 MAINTAIN", "FIX_OR_CUT": "🔴 FIX / CUT"}
T = {"PRIORITY": "⭐ PRIORITY", "EXPLORE": "EXPLORE", "DEPRIORITIZE": "deprioritize"}


def _n(x: float, nd: int = 0) -> str:
    return "n/a" if x == math.inf else f"{x:,.{nd}f}"


def to_markdown(r: MarketingReport) -> str:
    b = r.behavior
    L = [f"# Marketing Report (as of {r.as_of})", "", "## Summary", "", r.summary, "",
         "## 1. Customer behavior", "",
         f"Retention (customers older than 12 months, still buying): **{b.retention_rate:.0%}**. "
         f"Expected lifetime {b.lifetime_years} years. Annual revenue per customer {b.annual_revenue_per_customer:,.0f}. "
         f"**CLV (gross margin) {b.clv:,.0f}**.", "",
         "| Segment | Customers | 12m revenue | Share |", "|---|---|---|---|"]
    L += [f"| {s.segment} | {s.customers} | {s.revenue_12m:,.0f} | {s.revenue_share:.0%} |" for s in b.segments]
    risky = sorted([p for p in b.profiles if p.segment == "At Risk"], key=lambda p: -p.monetary_12m)[:5]
    if risky:
        L += ["", "Top At-Risk customers:", "", "| Customer | Industry | 12m revenue | Days since order | Churn risk |",
              "|---|---|---|---|---|"]
        L += [f"| {p.customer_id} | {p.industry} | {p.monetary_12m:,.0f} | {p.recency_days} | {p.churn_risk:.0%} |"
              for p in risky]
    L += ["", "## 2. Target markets", "",
          "| Market | Score | Tier | Our customers | Penetration | Size / Growth / Competition / Fit / Whitespace |",
          "|---|---|---|---|---|---|"]
    for m in r.markets:
        p = m.parts
        L.append(f"| {m.industry} / {m.region} | {m.score} | {T[m.tier]} | {m.customers} | {m.penetration:.1%} | "
                 f"{p['size']} / {p['growth']} / {p['competition']} / {p['fit']} / {p['whitespace']} |")
    L += ["", "## 3. Acquisition cost (CAC) by channel", "",
          f"Blended CAC: **{r.blended_cac:,.0f}**", "",
          "| Channel | Spend | Leads | Customers | Cost/lead | CAC | CLV | LTV:CAC | Payback (mo) | Verdict | Budget share |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in r.channels:
        L.append(f"| {c.channel} | {c.spend:,.0f} | {c.leads} | {c.customers}{'' if c.reliable else ' ⚠'} | {c.cost_per_lead:,.0f} | {_n(c.cac)} | "
                 f"{c.clv:,.0f} | {c.ltv_cac} | {_n(c.payback_months, 1)} | {V[c.verdict]} | {c.recommended_share:.0%} |")
    if any(not c.reliable for c in r.channels):
        L += ["", f"⚠ = fewer than {5} new customers in the period: the CAC is a weak estimate. "
                  "Treat the verdict as a hypothesis and test before moving large budgets."]
    L += ["", "## 4. Campaigns", "",
          f"Monthly budget allocated to campaigns: **{sum(c.budget for c in r.campaigns):,.0f}**. "
          f"Unallocated reserve: **{r.reserve:,.0f}** (hold it, or use it for capped tests of FIX / CUT channels "
          "and new markets).", ""]
    for c in r.campaigns:
        L += [f"### {c.name}", "",
              f"- **Target:** {c.target}", f"- **Channel:** {c.channel}",
              f"- **Budget:** {c.budget:,.0f}",
              f"- **Expected:** {c.expected_customers} customers, 12-month gross margin {c.expected_margin_12m:,.0f}, "
              f"ROI {c.roi_12m:.0%}"]
        if c.kpis:
            L.append("- **KPIs:** " + "; ".join(c.kpis))
        for x in c.messaging:
            L.append(f"- Message: {x}")
        if c.timeline:
            L.append("- **Timeline:** " + " → ".join(c.timeline))
        for x in c.notes:
            L.append(f"- Note: {x}")
        L.append("")
    return "\n".join(L) + "\n"
