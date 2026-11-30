from __future__ import annotations
import argparse
import json
from pathlib import Path
from .core import analyze


def main():
    p = argparse.ArgumentParser(description="Run deterministic marketing analysis")
    p.add_argument("--input", required=True, help="Path to marketing input JSON")
    p.add_argument("--output-dir", default="output")
    args = p.parse_args()
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    result = analyze(data)
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "marketing_report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [f"# Marketing analysis — {result['as_of']}", "",
             f"- Customers: {result['customer_count']}", f"- Orders: {result['order_count']}",
             f"- Retention: {result['retention_rate']}", f"- Gross-margin CLV: {result['clv_gross_margin']}", "",
             "## Channel economics", "| Channel | CAC | LTV:CAC | Payback months | Sample | Decision |", "|---|---:|---:|---:|---:|---|"]
    for c in result["channels"]:
        lines.append(f"| {c['channel']} | {c['cac']} | {c['ltv_cac']} | {c['payback_months']} | {c['new_customers']} | {c['verdict']} |")
    lines += ["", "## Market candidates", "| Market | Score | Rank | Tier |", "|---|---:|---:|---|"]
    for m in result["markets"]:
        lines.append(f"| {m['industry']} / {m['region']} | {m['score']} | {m['rank']} | {m['tier']} |")
    lines += ["", "## Guardrails", *[f"- {x}" for x in result["limitations"]], ""]
    (out / "marketing_report.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
