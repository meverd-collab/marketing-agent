import copy
import pytest
from marketing_agent.core import analyze, validate


@pytest.fixture
def data():
    return {
        "customers": [
            {"customer_id":"c1","region":"R","industry":"I","first_purchase":"2024-01-01","channel":"ads"},
            {"customer_id":"c2","region":"R","industry":"I","first_purchase":"2024-01-01","channel":"ads"},
            {"customer_id":"c3","region":"R","industry":"I","first_purchase":"2024-01-01","channel":"ads"},
            {"customer_id":"c4","region":"R","industry":"I","first_purchase":"2024-01-01","channel":"ads"},
            {"customer_id":"c5","region":"R","industry":"I","first_purchase":"2024-01-01","channel":"ads"},
        ],
        "orders": [
            {"order_id":f"o{i}","customer_id":f"c{i}","date":"2026-01-10","amount":1000}
            for i in range(1,6)
        ],
        "markets":[{"region":"R","industry":"I","market_size":100,"growth_pct":5,"competition":0.2}],
        "channel_spend":[{"month":"2026-01","channel":"ads","spend":1000,"leads":10,"new_customers":5}],
        "settings":{"as_of":"2026-02-01","monthly_budget":10000,"gross_margin_pct":30,
                    "target_ltv_cac":3,"max_payback_months":12,"retention_cost_per_customer":0,
                    "winback_save_rate":0.1,"minimum_new_customers_for_decision":5}
    }


def test_valid_input_and_deterministic(data):
    validate(data)
    assert analyze(data) == analyze(data)


def test_small_sample_never_scale(data):
    data["channel_spend"][0]["new_customers"] = 2
    result = analyze(data)
    assert result["channels"][0]["verdict"] == "INSUFFICIENT_EVIDENCE"
    assert result["channels"][0]["sample_reliable"] is False


def test_no_retention_evidence_means_no_clv(data):
    for c in data["customers"]:
        c["first_purchase"] = "2025-06-01"
    result = analyze(data)
    assert result["retention_rate"] is None
    assert result["clv_gross_margin"] is None
    assert result["channels"][0]["verdict"] == "INSUFFICIENT_EVIDENCE"


def test_future_order_rejected(data):
    data["orders"][0]["date"] = "2026-02-02"
    with pytest.raises(ValueError, match="after as_of"):
        analyze(data)


def test_duplicate_customer_rejected(data):
    data["customers"].append(copy.deepcopy(data["customers"][0]))
    with pytest.raises(ValueError, match="unique"):
        analyze(data)


def test_unknown_customer_order_rejected(data):
    data["orders"][0]["customer_id"] = "missing"
    with pytest.raises(ValueError, match="unknown customer"):
        analyze(data)


def test_duplicate_month_channel_rejected(data):
    data["channel_spend"].append(copy.deepcopy(data["channel_spend"][0]))
    with pytest.raises(ValueError, match="unique"):
        analyze(data)


def test_bad_competition_rejected(data):
    data["markets"][0]["competition"] = 1.2
    with pytest.raises(ValueError, match="between 0 and 1"):
        analyze(data)


def test_negative_spend_rejected(data):
    data["channel_spend"][0]["spend"] = -1
    with pytest.raises(ValueError, match=">= 0"):
        analyze(data)


def test_conversion_cannot_exceed_leads(data):
    data["channel_spend"][0]["new_customers"] = 11
    with pytest.raises(ValueError, match="cannot exceed"):
        analyze(data)


def test_budget_is_not_authorized(data):
    result = analyze(data)
    assert result["budget"]["allocated"] == 0
    assert result["budget"]["reserve"] == data["settings"]["monthly_budget"]
    assert result["budget"]["allocation_status"] == "NOT_AUTHORIZED_BY_ANALYSIS"


def test_market_score_is_marked_relative(data):
    result = analyze(data)
    assert result["markets"][0]["score_is_relative_to_input_markets"] is True


def test_empty_channels_and_markets_allowed(data):
    data["channel_spend"] = []
    data["markets"] = []
    result = analyze(data)
    assert result["channels"] == []
    assert result["markets"] == []


def test_cli_module_imports():
    from marketing_agent import cli
    assert callable(cli.main)


def test_non_finite_values_rejected(data):
    data["channel_spend"][0]["spend"] = float("inf")
    with pytest.raises(ValueError, match="finite"):
        analyze(data)


def test_non_integer_sample_threshold_rejected(data):
    data["settings"]["minimum_new_customers_for_decision"] = 2.5
    with pytest.raises(ValueError, match="integer"):
        analyze(data)


def test_compact_date_format_rejected(data):
    data["settings"]["as_of"] = "20260201"
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        analyze(data)


def test_order_before_first_purchase_rejected(data):
    data["orders"][0]["date"] = "2023-12-31"
    with pytest.raises(ValueError, match="before customer first_purchase"):
        analyze(data)


def test_future_spend_month_rejected(data):
    data["channel_spend"][0]["month"] = "2026-03"
    with pytest.raises(ValueError, match="after settings.as_of"):
        analyze(data)


def test_malformed_rows_return_validation_error(data):
    data["customers"][0] = "not-an-object"
    with pytest.raises(ValueError, match="entries must be objects"):
        analyze(data)


def test_declining_market_growth_is_valid(data):
    data["markets"][0]["growth_pct"] = -4
    assert analyze(data)["markets"][0]["score"] is not None


def test_invalid_minimum_sample_rejected_during_validation(data):
    data["settings"]["minimum_new_customers_for_decision"] = 0
    with pytest.raises(ValueError, match="integer >= 1"):
        validate(data)


def test_future_first_purchase_rejected(data):
    data["customers"][0]["first_purchase"] = "2026-02-02"
    with pytest.raises(ValueError, match="after as_of"):
        analyze(data)
