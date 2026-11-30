import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from marketing_agent import agents, tools  # noqa: E402
from marketing_agent.models import SpendRow  # noqa: E402

D = Path(__file__).parent.parent / "data"


def _load():
    return (tools.load_customers(D / "customers.csv"), tools.load_orders(D / "orders.csv"),
            tools.load_markets(D / "markets.csv"), tools.load_spend(D / "spend.csv"),
            tools.load_settings(D / "settings.csv"))


def _report():
    return agents.supervisor(*_load())


def test_quintile_scores_in_range_and_monotonic():
    v = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    s = tools.quintile_scores(v)
    assert min(s) == 1 and max(s) == 5 and s == sorted(s)
    assert tools.quintile_scores(v, higher_is_better=False)[0] == 5  # lowest recency is best


def test_classify_rules():
    assert tools.classify(5, 5, 5, 8, 10) == "Champions"
    assert tools.classify(1, 1, 1, 1, 30) == "New"
    assert tools.classify(2, 4, 4, 6, 250) == "At Risk"
    assert tools.classify(1, 1, 1, 2, 400) == "Lost"


def test_churn_risk_grows_with_recency():
    dates = ["2026-01-01", "2026-02-01", "2026-03-01"]
    risks = [tools.churn_risk(r, dates) for r in (10, 40, 70, 100, 400)]
    assert risks == sorted(risks) and risks[0] < risks[-1]


def test_retention_and_lifetime_bounds():
    b = _report().behavior
    assert 0 <= b.retention_rate <= 1
    assert 1 <= b.lifetime_years <= tools.LIFETIME_CAP_YEARS
    assert tools.lifetime_years(1.0) == tools.LIFETIME_CAP_YEARS


def test_segment_revenue_shares_sum_to_one():
    b = _report().behavior
    assert abs(sum(s.revenue_share for s in b.segments) - 1.0) < 0.01
    assert sum(s.customers for s in b.segments) == len(b.profiles)


def test_cac_is_spend_over_customers():
    r = _report()
    cust, orders, mk, spend, s = _load()
    for c in r.channels:
        rows = [x for x in spend if x.channel == c.channel]
        sp, n = sum(x.spend for x in rows), sum(x.new_customers for x in rows)
        assert abs(c.cac - sp / n) < 0.01


def test_zero_customers_gives_infinite_cac_and_cut():
    cust, orders, mk, spend, s = _load()
    spend = spend + [SpendRow("2026-11", "tv", 5000, 10, 0)]
    r = agents.supervisor(cust, orders, mk, spend, s)
    tv = [c for c in r.channels if c.channel == "tv"][0]
    assert tv.cac == math.inf and tv.verdict == "FIX_OR_CUT" and tv.recommended_share == 0


def test_verdict_thresholds():
    s = _load()[4]
    assert tools.verdict(5.0, 6, s) == "SCALE"
    assert tools.verdict(3.2, 6, s) == "MAINTAIN"
    assert tools.verdict(2.0, 6, s) == "FIX_OR_CUT"
    assert tools.verdict(5.0, 30, s) == "FIX_OR_CUT"  # too slow to pay back


def test_low_sample_flag():
    r = _report()
    for c in r.channels:
        assert c.reliable == (c.customers >= tools.MIN_RELIABLE_CUSTOMERS)


def test_market_weights_and_tiers():
    assert abs(sum(tools.MARKET_W.values()) - 1.0) < 1e-9
    r = _report()
    assert [m.tier for m in r.markets].count("PRIORITY") == 2
    assert [m.score for m in r.markets] == sorted((m.score for m in r.markets), reverse=True)


def test_budget_is_never_exceeded_and_reserve_adds_up():
    r = _report()
    s = _load()[4]
    spent = sum(c.budget for c in r.campaigns)
    assert spent <= s.monthly_budget + 0.01
    assert abs(spent + r.reserve - s.monthly_budget) < 0.05


def test_campaigns_use_only_proven_channels():
    r = _report()
    cut = {c.channel for c in r.channels if c.verdict == "FIX_OR_CUT"}
    for c in r.campaigns:
        if c.kind == "acquisition":
            assert not any(ch in c.channel for ch in cut)


def test_each_priority_market_gets_a_campaign():
    r = _report()
    acq = [c for c in r.campaigns if c.kind == "acquisition"]
    assert len(acq) == 2 and all(c.budget > 0 for c in acq)
