import json
from pathlib import Path

from marketing_agent.core import analyze


def test_demo_fixture_exercises_channel_guardrails_and_budget():
    fixture = Path(__file__).parents[1] / "data" / "demo_marketing_input.json"
    data = json.loads(fixture.read_text(encoding="utf-8"))
    result = analyze(data)

    assert result["customer_count"] == 10
    assert result["order_count"] == 20
    assert result["retention_rate"] == 1.0
    assert result["lifetime_years"] == 5.0

    channels = {row["channel"]: row for row in result["channels"]}
    assert channels["ads"]["new_customers"] == 8
    assert channels["ads"]["sample_reliable"] is True
    assert channels["ads"]["verdict"] == "SCALE"
    assert channels["referral"]["new_customers"] == 2
    assert channels["referral"]["sample_reliable"] is False
    assert channels["referral"]["verdict"] == "INSUFFICIENT_EVIDENCE"

    assert result["budget"]["allocated"] == 0
    assert result["budget"]["reserve"] == 20000
    assert result["budget"]["allocation_status"] == "NOT_AUTHORIZED_BY_ANALYSIS"
    assert all(m["score_is_relative_to_input_markets"] for m in result["markets"])


def test_demo_analysis_is_deterministic():
    fixture = Path(__file__).parents[1] / "data" / "demo_marketing_input.json"
    data = json.loads(fixture.read_text(encoding="utf-8"))
    assert analyze(data) == analyze(data)
