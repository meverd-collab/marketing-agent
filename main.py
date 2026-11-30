import dataclasses
import json
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
from marketing_agent import agents, explain, report, tools  # noqa: E402


def _json_safe(o):
    if isinstance(o, float) and math.isinf(o):
        return None
    if isinstance(o, dict):
        return {k: _json_safe(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_json_safe(v) for v in o]
    return o


def main() -> None:
    p = Path(os.getenv("DATA_DIR", "data"))
    s = tools.load_settings(p / "settings.csv")
    if os.getenv("AS_OF"):
        s.as_of = os.environ["AS_OF"]
    rep = agents.supervisor(tools.load_customers(p / "customers.csv"), tools.load_orders(p / "orders.csv"),
                            tools.load_markets(p / "markets.csv"), tools.load_spend(p / "spend.csv"), s)
    rep.summary = explain.explain(rep)
    out = Path("output")
    out.mkdir(exist_ok=True)
    md = report.to_markdown(rep)
    (out / "report.md").write_text(md, encoding="utf-8")
    (out / "report.json").write_text(json.dumps(_json_safe(dataclasses.asdict(rep)), indent=2,
                                                ensure_ascii=False), encoding="utf-8")
    print(md)
    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(md)


if __name__ == "__main__":
    main()
