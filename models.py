from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class Customer:
    customer_id: str
    region: str
    industry: str
    first_purchase: str
    channel: str


@dataclass
class Order:
    order_id: str
    customer_id: str
    date: str
    amount: float


@dataclass
class Market:
    region: str
    industry: str
    market_size: int
    growth_pct: float
    competition: float


@dataclass
class SpendRow:
    month: str
    channel: str
    spend: float
    leads: int
    new_customers: int


@dataclass
class Settings:
    as_of: str
    monthly_budget: float
    gross_margin_pct: float
    target_ltv_cac: float
    max_payback_months: float
    retention_cost_per_customer: float
    winback_save_rate: float


@dataclass
class CustomerProfile:
    customer_id: str
    industry: str
    region: str
    channel: str
    recency_days: int
    frequency_12m: int
    monetary_12m: float
    r: int
    f: int
    m: int
    segment: str
    churn_risk: float


@dataclass
class SegmentSummary:
    segment: str
    customers: int
    revenue_12m: float
    revenue_share: float


@dataclass
class BehaviorReport:
    profiles: list[CustomerProfile]
    segments: list[SegmentSummary]
    retention_rate: float
    lifetime_years: float
    annual_revenue_per_customer: float
    clv: float
    channel_annual_revenue: dict = field(default_factory=dict)


@dataclass
class MarketScore:
    region: str
    industry: str
    score: float
    tier: str  # PRIORITY | EXPLORE | DEPRIORITIZE
    customers: int
    penetration: float
    parts: dict = field(default_factory=dict)


@dataclass
class ChannelEconomics:
    channel: str
    spend: float
    leads: int
    customers: int
    cost_per_lead: float
    conversion: float
    cac: float
    clv: float
    ltv_cac: float
    payback_months: float
    verdict: str  # SCALE | MAINTAIN | FIX_OR_CUT
    recommended_share: float = 0.0
    monthly_spend: float = 0.0
    reliable: bool = True  # False when fewer than MIN_RELIABLE_CUSTOMERS new customers


@dataclass
class Campaign:
    name: str
    kind: str  # acquisition | winback
    target: str
    channel: str
    budget: float
    expected_customers: float
    expected_margin_12m: float
    roi_12m: float
    kpis: list[str] = field(default_factory=list)
    messaging: list[str] = field(default_factory=list)
    timeline: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class MarketingReport:
    as_of: str
    behavior: BehaviorReport
    markets: list[MarketScore]
    channels: list[ChannelEconomics]
    campaigns: list[Campaign]
    blended_cac: float = 0.0
    reserve: float = 0.0
    summary: str = ""
