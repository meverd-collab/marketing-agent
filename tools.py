"""Deterministic marketing calculations. No LLM here, so results are reproducible and testable."""
from __future__ import annotations
import csv
from datetime import date
from pathlib import Path

from .models import Customer, Market, Order, Settings, SpendRow

LIFETIME_CAP_YEARS = 5.0
MIN_RELIABLE_CUSTOMERS = 5  # below this a channel's CAC is a weak estimate
MARKET_W = {"size": 0.25, "growth": 0.20, "competition": 0.20, "fit": 0.20, "whitespace": 0.15}


def d(s: str) -> date:
    return date.fromisoformat(s)


def _read(path) -> list[dict]:
    with open(Path(path), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_customers(path) -> list[Customer]:
    return [Customer(r["customer_id"], r["region"], r["industry"], r["first_purchase"], r["channel"])
            for r in _read(path)]


def load_orders(path) -> list[Order]:
    return [Order(r["order_id"], r["customer_id"], r["date"], float(r["amount"])) for r in _read(path)]


def load_markets(path) -> list[Market]:
    return [Market(r["region"], r["industry"], int(r["market_size"]), float(r["growth_pct"]),
                   float(r["competition"])) for r in _read(path)]


def load_spend(path) -> list[SpendRow]:
    return [SpendRow(r["month"], r["channel"], float(r["spend"]), int(r["leads"]), int(r["new_customers"]))
            for r in _read(path)]


def load_settings(path) -> Settings:
    r = _read(path)[0]
    return Settings(r["as_of"], float(r["monthly_budget"]), float(r["gross_margin_pct"]),
                    float(r["target_ltv_cac"]), float(r["max_payback_months"]),
                    float(r["retention_cost_per_customer"]), float(r["winback_save_rate"]))


# ---------- RFM ----------
def quintile_scores(values: list[float], higher_is_better: bool = True) -> list[int]:
    """Percentile-based 1..5 score. Ties get the same score."""
    n = len(values)
    out = []
    for v in values:
        pct = sum(1 for x in values if x < v) / n if n else 0
        s = min(5, 1 + int(5 * pct))
        out.append(s if higher_is_better else 6 - s)
    return out


def classify(r: int, f: int, m: int, orders_total: int, recency: int) -> str:
    if orders_total == 1 and recency <= 90:
        return "New"
    if r >= 4 and f >= 4:
        return "Champions"
    if r >= 3 and f >= 3:
        return "Loyal"
    if r <= 2 and (f >= 3 or m >= 4):
        return "At Risk"
    if r <= 2:
        return "Lost"
    return "Potential"


def churn_risk(recency: int, order_dates: list[str]) -> float:
    ds = sorted(d(x) for x in order_dates)
    gaps = [(b - a).days for a, b in zip(ds, ds[1:])]
    interval = max(sum(gaps) / len(gaps), 20) if gaps else 180.0
    ratio = recency / interval
    return 0.10 if ratio < 1 else 0.30 if ratio < 1.5 else 0.50 if ratio < 2 else 0.75 if ratio < 3 else 0.90


def retention_rate(customers: list[Customer], last_order: dict[str, date], as_of: date) -> float:
    """Of customers acquired more than 12 months ago, share that still ordered in the last 12 months."""
    old = [c for c in customers if (as_of - d(c.first_purchase)).days > 365]
    if not old:
        return 0.0
    active = [c for c in old if c.customer_id in last_order and (as_of - last_order[c.customer_id]).days <= 365]
    return len(active) / len(old)


def lifetime_years(retention: float) -> float:
    return LIFETIME_CAP_YEARS if retention >= 1 else min(LIFETIME_CAP_YEARS, max(1.0, 1 / (1 - retention)))


def annual_revenue_rate(customers: list[Customer], revenue: dict[str, float], as_of: date) -> float:
    """Revenue per customer-year. Tenure is floored at 90 days so brand-new customers do not inflate it."""
    years = sum(max((as_of - d(c.first_purchase)).days, 90) / 365 for c in customers)
    total = sum(revenue.get(c.customer_id, 0.0) for c in customers)
    return total / years if years else 0.0


# ---------- channels ----------
def verdict(ltv_cac: float, payback: float, s: Settings) -> str:
    if ltv_cac >= s.target_ltv_cac * 1.3 and payback <= s.max_payback_months:
        return "SCALE"
    if ltv_cac >= s.target_ltv_cac and payback <= s.max_payback_months:
        return "MAINTAIN"
    return "FIX_OR_CUT"


# ---------- markets ----------
def minmax(v: float, values: list[float]) -> float:
    lo, hi = min(values), max(values)
    return 1.0 if hi == lo else (v - lo) / (hi - lo)
