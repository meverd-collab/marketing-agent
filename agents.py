"""Four agents + a supervisor:
Behavior -> Channel economics (CAC) -> Target markets -> Campaign design."""
from __future__ import annotations
import math
from collections import defaultdict
from datetime import timedelta

from . import tools
from .models import (BehaviorReport, Campaign, ChannelEconomics, Customer, CustomerProfile, Market,
                     MarketingReport, MarketScore, Order, Settings, SegmentSummary, SpendRow)

SEGMENT_ORDER = ["Champions", "Loyal", "New", "Potential", "At Risk", "Lost"]
SATURATION = 0.30  # fewer new customers per $ in more competitive markets
SCALE_CAP = 2.0    # a channel can absorb at most 2x its recent average monthly spend


# 1) Customer Behavior Agent: RFM, churn risk, retention, CLV
def behavior_agent(customers: list[Customer], orders: list[Order], s: Settings) -> BehaviorReport:
    as_of = tools.d(s.as_of)
    by_cust: dict[str, list[Order]] = defaultdict(list)
    for o in orders:
        if tools.d(o.date) <= as_of:
            by_cust[o.customer_id].append(o)
    last_order = {k: max(tools.d(o.date) for o in v) for k, v in by_cust.items()}
    window = as_of - timedelta(days=365)
    rec, freq, mon, rows = [], [], [], []
    for c in customers:
        os_ = by_cust.get(c.customer_id, [])
        recency = (as_of - last_order[c.customer_id]).days if os_ else 9999
        recent = [o for o in os_ if tools.d(o.date) > window]
        rec.append(recency)
        freq.append(len(recent))
        mon.append(sum(o.amount for o in recent))
        rows.append((c, os_, recency))
    rs = tools.quintile_scores(rec, higher_is_better=False)
    fs = tools.quintile_scores(freq)
    ms = tools.quintile_scores(mon)
    profiles = []
    for (c, os_, recency), r, f, m, fr, mo in zip(rows, rs, fs, ms, freq, mon):
        profiles.append(CustomerProfile(
            c.customer_id, c.industry, c.region, c.channel, recency, fr, round(mo, 2), r, f, m,
            tools.classify(r, f, m, len(os_), recency),
            tools.churn_risk(recency, [o.date for o in os_]) if os_ else 0.9))
    total_rev = sum(p.monetary_12m for p in profiles) or 1.0
    segs = []
    for name in SEGMENT_ORDER:
        grp = [p for p in profiles if p.segment == name]
        rev = sum(p.monetary_12m for p in grp)
        segs.append(SegmentSummary(name, len(grp), round(rev, 2), round(rev / total_rev, 3)))
    ret = tools.retention_rate(customers, last_order, as_of)
    life = tools.lifetime_years(ret)
    revenue = {k: sum(o.amount for o in v) for k, v in by_cust.items()}
    ann = tools.annual_revenue_rate(customers, revenue, as_of)
    gm = s.gross_margin_pct / 100
    ch_ann = {}
    for ch in sorted({c.channel for c in customers}):
        grp = [c for c in customers if c.channel == ch]
        ch_ann[ch] = round(tools.annual_revenue_rate(grp, revenue, as_of), 2)
    return BehaviorReport(profiles, segs, round(ret, 3), round(life, 2), round(ann, 2),
                          round(ann * gm * life, 2), ch_ann)


# 2) CAC Agent: acquisition cost, LTV:CAC, payback per channel
def cac_agent(spend: list[SpendRow], beh: BehaviorReport, s: Settings) -> list[ChannelEconomics]:
    gm = s.gross_margin_pct / 100
    out = []
    for ch in sorted({r.channel for r in spend}):
        rows = [r for r in spend if r.channel == ch]
        sp, leads, cust = sum(r.spend for r in rows), sum(r.leads for r in rows), sum(r.new_customers for r in rows)
        ann_rev = beh.channel_annual_revenue.get(ch) or beh.annual_revenue_per_customer
        ann_margin = ann_rev * gm
        clv = ann_margin * beh.lifetime_years
        cac = sp / cust if cust else math.inf
        ltv_cac = clv / cac if cac and cac != math.inf else 0.0
        payback = cac / (ann_margin / 12) if ann_margin and cac != math.inf else math.inf
        out.append(ChannelEconomics(
            ch, sp, leads, cust, round(sp / leads, 2) if leads else 0.0,
            round(cust / leads, 3) if leads else 0.0,
            round(cac, 2) if cac != math.inf else math.inf, round(clv, 2), round(ltv_cac, 2),
            round(payback, 1) if payback != math.inf else math.inf,
            tools.verdict(ltv_cac, payback, s),
            monthly_spend=round(sp / len({r.month for r in rows}), 2),
            reliable=cust >= tools.MIN_RELIABLE_CUSTOMERS))
    out.sort(key=lambda e: -e.ltv_cac)
    # budget share proportional to LTV:CAC for channels that pass the target; others get nothing
    ok = [e for e in out if e.verdict != "FIX_OR_CUT"]
    tot = sum(e.ltv_cac for e in ok)
    for e in ok:
        e.recommended_share = round(e.ltv_cac / tot, 3) if tot else 0.0
    return out


# 3) Market Agent: which markets to target?
def market_agent(markets: list[Market], customers: list[Customer], beh: BehaviorReport) -> list[MarketScore]:
    rev = {p.customer_id: p.monetary_12m for p in beh.profiles}
    stats = []
    for m in markets:
        mine = [c for c in customers if c.region == m.region and c.industry == m.industry]
        rpc = sum(rev.get(c.customer_id, 0) for c in mine) / len(mine) if mine else None
        stats.append((m, len(mine), len(mine) / m.market_size, rpc))
    rpcs = [x[3] for x in stats if x[3] is not None]
    pens = [x[2] for x in stats]
    sizes, growths = [m.market_size for m in markets], [m.growth_pct for m in markets]
    out = []
    for m, n, pen, rpc in stats:
        parts = {
            "size": tools.minmax(m.market_size, sizes),
            "growth": tools.minmax(m.growth_pct, growths),
            "competition": 1 - m.competition,
            "fit": tools.minmax(rpc, rpcs) if rpc is not None and len(rpcs) > 1 else 0.5,
            "whitespace": 1 - tools.minmax(pen, pens),
        }
        score = round(100 * sum(tools.MARKET_W[k] * v for k, v in parts.items()), 1)
        out.append(MarketScore(m.region, m.industry, score, "", n, round(pen, 4),
                               {k: round(v, 2) for k, v in parts.items()}))
    out.sort(key=lambda x: -x.score)
    for i, x in enumerate(out):
        x.tier = "PRIORITY" if i < 2 else "EXPLORE" if i < 5 else "DEPRIORITIZE"
    return out


# 4) Campaign Agent: design campaigns within the budget
def campaign_agent(beh: BehaviorReport, markets: list[MarketScore], mk_raw: list[Market],
                   channels: list[ChannelEconomics], s: Settings) -> list[Campaign]:
    gm = s.gross_margin_pct / 100
    campaigns: list[Campaign] = []
    budget = s.monthly_budget

    # --- win-back / retention campaign for At Risk customers ---
    at_risk = sorted([p for p in beh.profiles if p.segment == "At Risk"], key=lambda p: -p.monetary_12m)
    wb_cost = 0.0
    if at_risk:
        wb_cost = min(len(at_risk) * s.retention_cost_per_customer, 0.25 * budget)
        saved = len(at_risk) * s.winback_save_rate
        avg_margin = sum(p.monetary_12m for p in at_risk) / len(at_risk) * gm
        rec_margin = saved * avg_margin
        campaigns.append(Campaign(
            name="Win-back: valuable customers going quiet", kind="winback",
            target=f"{len(at_risk)} At-Risk customers (revenue at risk {sum(p.monetary_12m for p in at_risk):,.0f})",
            channel="email + account manager call", budget=round(wb_cost, 2),
            expected_customers=round(saved, 1), expected_margin_12m=round(rec_margin, 2),
            roi_12m=round((rec_margin - wb_cost) / wb_cost, 2) if wb_cost else 0.0,
            kpis=[f"Reactivate >= {max(1, round(saved))} customers", "Reply rate >= 25%",
                  "Churn risk < 0.5 for reactivated accounts"],
            messaging=["Personal check-in from the account manager, not a mass mailing.",
                       "Offer something tied to their last purchase (service review, loyalty terms).",
                       "Prioritise by revenue: " + ", ".join(p.customer_id for p in at_risk[:5]) + "."],
            timeline=["Week 1: personal calls to top 5 by revenue", "Week 2: email sequence to the rest",
                      "Week 3: second touch + offer", "Week 4: review reactivations"],
            notes=["Controlled by retention_cost_per_customer and winback_save_rate in settings.csv."]))

    # --- acquisition campaigns: top priority markets, channel mix limited by channel capacity ---
    pool = budget - wb_cost
    eligible = [c for c in channels if c.verdict != "FIX_OR_CUT" and c.cac != math.inf]  # sorted by LTV:CAC
    priority = [m for m in markets if m.tier == "PRIORITY"]
    tot_score = sum(m.score for m in priority) or 1
    comp = {(m.region, m.industry): m.competition for m in mk_raw}
    for m in priority:
        share = m.score / tot_score  # each market gets its share of budget AND of channel capacity
        market_budget = pool * share
        remaining, mix, exp_cust, margin12, kpis = market_budget, [], 0.0, 0.0, []
        for ch in eligible:
            if remaining <= 0:
                break
            room = SCALE_CAP * ch.monthly_spend * share
            amt = min(remaining, room)
            if amt <= 0:
                continue
            remaining -= amt
            n = amt / ch.cac * (1 - SATURATION * comp.get((m.region, m.industry), 0.5))
            exp_cust += n
            margin12 += n * ch.clv / beh.lifetime_years
            mix.append((ch, amt))
            kpis.append(f"{ch.channel}: CAC <= {ch.cac:,.0f}"
                        + (f", leads ~ {amt / ch.cost_per_lead:,.0f}" if ch.cost_per_lead else ""))
        spent = market_budget - remaining
        name = f"Acquire: {m.industry} in {m.region}"
        if not mix:
            campaigns.append(Campaign(name, "acquisition", f"{m.industry}/{m.region}", "test only",
                                      0.0, 0, 0, 0, notes=[
                                          "No channel with proven LTV:CAC and spare capacity. Run a small test only."]))
            continue
        proof = [p for p in beh.profiles if p.industry == m.industry and p.segment in ("Champions", "Loyal")]
        msg = [f"Lead with proof: {len(proof)} loyal/champion customers already in {m.industry}."
               if proof else f"No reference customers yet in {m.industry}: lead with a pilot offer.",
               f"Message the {m.industry} pain point, not product features.",
               "CTA = demo or pilot request on every channel."]
        campaigns.append(Campaign(
            name=name, kind="acquisition", target=f"{m.industry} accounts in {m.region} (score {m.score})",
            channel=" + ".join(f"{c.channel} ({a:,.0f})" for c, a in mix), budget=round(spent, 2),
            expected_customers=round(exp_cust, 1), expected_margin_12m=round(margin12, 2),
            roi_12m=round((margin12 - spent) / spent, 2) if spent else 0.0,
            kpis=kpis + ["Lead->customer conversion at or above each channel's recent rate"],
            messaging=msg,
            timeline=["Week 1: audience list + creative", "Weeks 2-3: launch and daily monitoring",
                      "Week 4: optimise (pause worst audiences)", "Week 5: review vs KPIs, decide scale/stop"],
            notes=[f"Stop-loss per channel: pause if CAC after week 3 exceeds 1.3x its target "
                   f"({', '.join(f'{c.channel} {1.3 * c.cac:,.0f}' for c, _ in mix)}).",
                   f"Budget per channel capped at {SCALE_CAP:.0f}x its recent monthly spend "
                   f"(channels do not scale linearly with money)."]
                  + (["Part of this market's budget could not be placed (no channel capacity left)."]
                     if remaining > 1 else [])))
    return campaigns


def supervisor(customers, orders, markets, spend, s: Settings) -> MarketingReport:
    beh = behavior_agent(customers, orders, s)
    chans = cac_agent(spend, beh, s)
    mk = market_agent(markets, customers, beh)
    camps = campaign_agent(beh, mk, markets, chans, s)
    tot_sp = sum(c.spend for c in chans)
    tot_cu = sum(c.customers for c in chans)
    reserve = max(0.0, s.monthly_budget - sum(c.budget for c in camps))
    return MarketingReport(s.as_of, beh, mk, chans, camps, round(tot_sp / tot_cu, 2) if tot_cu else 0.0,
                           round(reserve, 2))
