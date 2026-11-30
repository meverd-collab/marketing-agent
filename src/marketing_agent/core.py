from __future__ import annotations

from collections import defaultdict
from datetime import date
from math import isfinite
from statistics import mean


def _date(value, field):
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError(f"{field} must be an ISO date YYYY-MM-DD")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{field} must be an ISO date YYYY-MM-DD") from None
    if parsed.isoformat() != value:
        raise ValueError(f"{field} must be an ISO date YYYY-MM-DD")
    return parsed


def _number(row, key, *, minimum=0):
    value = row.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{key} must be numeric")
    if not isfinite(float(value)):
        raise ValueError(f"{key} must be finite")
    if value < minimum:
        raise ValueError(f"{key} must be >= {minimum}")
    return float(value)


def validate(data):
    required = ("customers", "orders", "markets", "channel_spend", "settings")
    if not isinstance(data, dict) or any(not isinstance(data.get(k), list) for k in required[:-1]) or not isinstance(data.get("settings"), dict):
        raise ValueError("input must contain customers, orders, markets, channel_spend arrays and settings object")
    for key in required[:-1]:
        if any(not isinstance(row, dict) for row in data[key]):
            raise ValueError(f"{key} entries must be objects")
    s = data["settings"]
    as_of = _date(s.get("as_of"), "settings.as_of")
    budget = _number(s, "monthly_budget")
    margin = _number(s, "gross_margin_pct")
    if margin > 100:
        raise ValueError("gross_margin_pct must be <= 100")
    target = _number(s, "target_ltv_cac")
    payback = _number(s, "max_payback_months")
    if target <= 0 or payback <= 0:
        raise ValueError("target_ltv_cac and max_payback_months must be > 0")
    retention_cost = _number(s, "retention_cost_per_customer")
    winback_rate = _number(s, "winback_save_rate")
    if winback_rate > 1:
        raise ValueError("winback_save_rate must be between 0 and 1")
    min_sample = s.get("minimum_new_customers_for_decision", 5)
    if isinstance(min_sample, bool) or not isinstance(min_sample, int) or min_sample < 1:
        raise ValueError("minimum_new_customers_for_decision must be an integer >= 1")
    customers = data["customers"]
    ids = set()
    for c in customers:
        cid = c.get("customer_id")
        if not isinstance(cid, str) or not cid.strip() or cid in ids:
            raise ValueError("customer_id must be non-empty and unique")
        ids.add(cid)
        first_purchase = _date(c.get("first_purchase"), f"customer {cid}.first_purchase")
        if first_purchase > as_of:
            raise ValueError(f"customer {cid}.first_purchase is after as_of")
        for key in ("region", "industry", "channel"):
            if not isinstance(c.get(key), str) or not c[key].strip():
                raise ValueError(f"customer {cid}.{key} is required")
    order_ids = set()
    first_purchase_by_id = {c["customer_id"]: _date(c["first_purchase"], "first_purchase") for c in customers}
    for o in data["orders"]:
        oid, cid = o.get("order_id"), o.get("customer_id")
        if not isinstance(oid, str) or not oid.strip() or oid in order_ids:
            raise ValueError("order_id must be non-empty and unique")
        order_ids.add(oid)
        if cid not in ids:
            raise ValueError(f"order {oid} references unknown customer_id")
        od = _date(o.get("date"), f"order {oid}.date")
        if od > as_of:
            raise ValueError(f"order {oid}.date is after as_of")
        if od < first_purchase_by_id[cid]:
            raise ValueError(f"order {oid}.date is before customer first_purchase")
        _number(o, "amount")
    market_keys = set()
    for m in data["markets"]:
        key = (m.get("region"), m.get("industry"))
        if not all(isinstance(x, str) and x.strip() for x in key) or key in market_keys:
            raise ValueError("market region/industry must be non-empty and unique")
        market_keys.add(key)
        _number(m, "market_size", minimum=0.000001)
        _number(m, "growth_pct", minimum=-100)
        comp = _number(m, "competition")
        if comp > 1:
            raise ValueError("market competition must be between 0 and 1")
    spend_keys = set()
    for r in data["channel_spend"]:
        month, channel = r.get("month"), r.get("channel")
        try:
            if not isinstance(month, str) or len(month) != 7 or date.fromisoformat(month + "-01").strftime("%Y-%m") != month:
                raise ValueError
        except ValueError:
            raise ValueError("channel_spend.month must be YYYY-MM") from None
        if not isinstance(channel, str) or not channel.strip() or (month, channel) in spend_keys:
            raise ValueError("channel_spend month/channel must be non-empty and unique")
        spend_month = date.fromisoformat(month + "-01")
        if spend_month > as_of.replace(day=1):
            raise ValueError(f"channel_spend month {month} is after settings.as_of")
        spend_keys.add((month, channel))
        _number(r, "spend")
        for k in ("leads", "new_customers"):
            v = _number(r, k)
            if int(v) != v:
                raise ValueError(f"{k} must be an integer")
        if r["new_customers"] > r["leads"]:
            raise ValueError("new_customers cannot exceed leads")
    return as_of


def _quantile_scores(values, higher=True):
    if not values:
        return []
    ordered = sorted(values)
    result = []
    for value in values:
        rank = sum(x < value for x in ordered) / len(ordered)
        score = min(5, 1 + int(5 * rank))
        result.append(score if higher else 6 - score)
    return result


def analyze(data):
    as_of = validate(data)
    s = data["settings"]
    customers, orders = data["customers"], data["orders"]
    by_customer = defaultdict(list)
    for o in orders:
        by_customer[o["customer_id"]].append(o)
    profiles = []
    for c in customers:
        own = by_customer[c["customer_id"]]
        last = max((_date(o["date"], "order.date") for o in own), default=None)
        recency = (as_of - last).days if last else None
        cutoff = as_of.toordinal() - 365
        recent = [o for o in own if _date(o["date"], "order.date").toordinal() > cutoff]
        profiles.append({
            "customer_id": c["customer_id"], "region": c["region"], "industry": c["industry"],
            "channel": c["channel"], "recency_days": recency, "frequency_12m": len(recent),
            "revenue_12m": sum(float(o["amount"]) for o in recent),
            "revenue_all_time": sum(float(o["amount"]) for o in own),
        })
    active_old = [c for c in customers if (as_of - _date(c["first_purchase"], "first_purchase")).days > 365]
    retained = sum(1 for c in active_old if any(
        (as_of - _date(o["date"], "order.date")).days <= 365 for o in by_customer[c["customer_id"]]))
    retention = retained / len(active_old) if active_old else None
    lifetime = min(5.0, 1 / (1 - retention)) if retention is not None and retention < 1 else (5.0 if retention == 1 else None)
    total_revenue = sum(p["revenue_all_time"] for p in profiles)
    tenure_years = sum(max((as_of - _date(c["first_purchase"], "first_purchase")).days, 90) / 365 for c in customers)
    annual_revenue = total_revenue / tenure_years if tenure_years else 0.0
    gross_margin = float(s["gross_margin_pct"]) / 100
    clv = annual_revenue * gross_margin * lifetime if lifetime is not None else None

    channel_revenue = defaultdict(float)
    channel_tenure = defaultdict(float)
    for c, p in zip(customers, profiles):
        channel_revenue[c["channel"]] += p["revenue_all_time"]
        channel_tenure[c["channel"]] += max((as_of - _date(c["first_purchase"], "first_purchase")).days, 90) / 365
    channel_annual = {k: channel_revenue[k] / channel_tenure[k] for k in channel_revenue if channel_tenure[k]}

    spend_by_channel = defaultdict(list)
    for row in data["channel_spend"]:
        spend_by_channel[row["channel"]].append(row)
    channels = []
    min_sample = s.get("minimum_new_customers_for_decision", 5)
    for channel, rows in sorted(spend_by_channel.items()):
        spend = sum(float(x["spend"]) for x in rows)
        leads = sum(int(x["leads"]) for x in rows)
        acquired = sum(int(x["new_customers"]) for x in rows)
        cac = spend / acquired if acquired else None
        ann_rev = channel_annual.get(channel)
        channel_clv = ann_rev * gross_margin * lifetime if ann_rev is not None and lifetime is not None else None
        ratio = channel_clv / cac if channel_clv is not None and cac else None
        payback = cac / (ann_rev * gross_margin / 12) if cac is not None and ann_rev and gross_margin else None
        reliable = acquired >= min_sample
        if not reliable or ratio is None or payback is None:
            verdict = "INSUFFICIENT_EVIDENCE"
        elif ratio >= float(s["target_ltv_cac"]) * 1.3 and payback <= float(s["max_payback_months"]):
            verdict = "SCALE"
        elif ratio >= float(s["target_ltv_cac"]) and payback <= float(s["max_payback_months"]):
            verdict = "MAINTAIN"
        else:
            verdict = "FIX_OR_CUT"
        months = len({x["month"] for x in rows})
        channels.append({
            "channel": channel, "spend": round(spend, 2), "leads": leads, "new_customers": acquired,
            "cost_per_lead": round(spend / leads, 2) if leads else None,
            "cac": round(cac, 2) if cac is not None else None,
            "channel_clv": round(channel_clv, 2) if channel_clv is not None else None,
            "ltv_cac": round(ratio, 3) if ratio is not None else None,
            "payback_months": round(payback, 2) if payback is not None else None,
            "sample_reliable": reliable, "verdict": verdict,
            "average_monthly_spend": round(spend / months, 2) if months else 0,
        })

    markets = data["markets"]
    size_values = [float(m["market_size"]) for m in markets]
    growth_values = [float(m["growth_pct"]) for m in markets]
    scores = []
    for m in markets:
        known = [p for p in profiles if p["region"] == m["region"] and p["industry"] == m["industry"]]
        market_revenue_per_customer = sum(p["revenue_12m"] for p in known) / len(known) if known else None
        fit_values = [sum(p["revenue_12m"] for p in [q for q in profiles if q["region"] == x["region"] and q["industry"] == x["industry"]]) /
                      max(1, sum(1 for q in profiles if q["region"] == x["region"] and q["industry"] == x["industry"]))
                      for x in markets]
        fit = (market_revenue_per_customer / max(fit_values)) if market_revenue_per_customer is not None and max(fit_values, default=0) else None
        size = (float(m["market_size"]) - min(size_values)) / (max(size_values) - min(size_values)) if max(size_values) > min(size_values) else 1.0
        growth = (float(m["growth_pct"]) - min(growth_values)) / (max(growth_values) - min(growth_values)) if max(growth_values) > min(growth_values) else 1.0
        parts = {"relative_size": size, "relative_growth": growth, "low_competition": 1 - float(m["competition"]), "customer_fit": fit}
        available = {"relative_size": .25, "relative_growth": .20, "low_competition": .20, "customer_fit": .35}
        usable = {k: v for k, v in parts.items() if v is not None}
        denom = sum(available[k] for k in usable)
        score = 100 * sum(available[k] * v for k, v in usable.items()) / denom if denom else None
        scores.append({"region": m["region"], "industry": m["industry"], "score": round(score, 1) if score is not None else None,
                       "score_is_relative_to_input_markets": True, "customers": len(known), "components": parts})
    scores.sort(key=lambda x: (x["score"] is None, -(x["score"] or 0)))
    for i, m in enumerate(scores):
        m["rank"] = i + 1 if m["score"] is not None else None
        m["tier"] = "PRIORITY_CANDIDATE" if i < 2 and m["score"] is not None else "EXPLORE" if m["score"] is not None else "INSUFFICIENT_EVIDENCE"

    segments = {"Champions": 0, "Loyal": 0, "New": 0, "Potential": 0, "At Risk": 0, "Lost": 0}
    for p in profiles:
        if p["recency_days"] is None:
            segment = "New"
        elif p["recency_days"] > 365:
            segment = "Lost"
        elif p["recency_days"] > 180:
            segment = "At Risk"
        elif p["frequency_12m"] >= 4 and p["revenue_12m"] > 0:
            segment = "Champions"
        elif p["frequency_12m"] >= 2:
            segment = "Loyal"
        elif p["frequency_12m"] == 1:
            segment = "Potential"
        else:
            segment = "New"
        p["segment"] = segment
        segments[segment] += 1
    return {
        "as_of": str(as_of), "customer_count": len(customers), "order_count": len(orders),
        "retention_rate": round(retention, 4) if retention is not None else None,
        "lifetime_years": round(lifetime, 3) if lifetime is not None else None,
        "annual_revenue_per_customer": round(annual_revenue, 2),
        "clv_gross_margin": round(clv, 2) if clv is not None else None,
        "segments": segments, "channels": channels, "markets": scores,
        "budget": {"monthly_budget": float(s["monthly_budget"]), "allocated": 0.0,
                   "reserve": float(s["monthly_budget"]), "allocation_status": "NOT_AUTHORIZED_BY_ANALYSIS"},
        "profiles": profiles,
        "limitations": [
            "Market scores are relative only to the markets included in this input; they are not market-size estimates.",
            "A channel is not eligible for scaling when its acquisition sample is below the configured minimum.",
            "No campaign spend is authorized or allocated by this analysis.",
            "CLV is unavailable when a retention-based lifetime cannot be estimated.",
        ],
    }
