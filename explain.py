"""Optional LLM layer. Numbers come from code; Claude only writes the executive summary.
Without ANTHROPIC_API_KEY a template summary is used."""
from __future__ import annotations
import dataclasses
import json
import math
import os

from .models import MarketingReport

MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")


def _fallback(r: MarketingReport) -> str:
    seg = {s.segment: s for s in r.behavior.segments}
    best = [c for c in r.channels if c.verdict == "SCALE"]
    cut = [c for c in r.channels if c.verdict == "FIX_OR_CUT"]
    top = [m for m in r.markets if m.tier == "PRIORITY"]
    ar = seg.get("At Risk")
    parts = [f"Blended CAC {r.blended_cac:,.0f}; CLV {r.behavior.clv:,.0f}; retention {r.behavior.retention_rate:.0%}."]
    if ar and ar.customers:
        parts.append(f"{ar.customers} At-Risk customers hold {ar.revenue_share:.0%} of 12-month revenue.")
    if best:
        parts.append("Scale: " + ", ".join(c.channel for c in best) + ".")
    if cut:
        parts.append("Fix or cut: " + ", ".join(c.channel for c in cut) + ".")
    if top:
        parts.append("Priority markets: " + ", ".join(f"{m.industry}/{m.region}" for m in top) + ".")
    if r.reserve > 0:
        parts.append(f"Budget reserve left unallocated (no channel capacity): {r.reserve:,.0f}.")
    return " ".join(parts)


def _clean(o):
    if isinstance(o, float) and math.isinf(o):
        return None
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_clean(v) for v in o]
    return o


def explain(r: MarketingReport) -> str:
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key:
        return _fallback(r)
    try:
        import anthropic
        data = _clean(dataclasses.asdict(r))
        data.pop("summary", None)
        data["behavior"].pop("profiles", None)  # keep the prompt small
        msg = anthropic.Anthropic(api_key=key).messages.create(
            model=MODEL, max_tokens=500,
            system=("You are a marketing analyst. Write a 4-6 sentence executive summary in English "
                    "for the CMO. Use ONLY the numbers provided. Cover customer health, which channels to "
                    "scale or cut by LTV:CAC, priority markets and the campaigns' expected return. "
                    "Do not invent facts."),
            messages=[{"role": "user", "content": json.dumps(data, ensure_ascii=False)}])
        return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()
    except Exception as exc:
        return _fallback(r) + f" (LLM unavailable: {type(exc).__name__})"
