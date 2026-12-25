"""CLI: python -m variance_analyst data/sample_budget_vs_actuals.csv --pct 0.1 --abs 5000 --run-rate-months 2

Rows with a blank actual are open months; when present, a full-year outlook section is added
(--forecast-method trend|run-rate, --trailing-months N). --xlsx report.xlsx also saves an Excel workbook.
--check-grounding verifies every number in the commentary appears in the computed facts."""
import argparse
import sys

from .commentary import generate_commentary
from .core import compute_variances, load_csv
from .forecast import DEFAULT_TRAILING, METHODS, TREND, forecast_full_year, has_open_months
from .grounding import format_grounding, verify_grounding


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="AI financial variance analyst")
    p.add_argument("csv")
    p.add_argument("--pct", type=float, default=0.10, help="materiality % threshold (0.10 = 10%%)")
    p.add_argument("--abs", type=float, default=5000, help="materiality $ threshold")
    p.add_argument("--run-rate-months", type=int, default=2, metavar="N",
                   help="flag a variance as run-rate when material in the same direction for N+ consecutive "
                        "months (default 2)")
    p.add_argument("--forecast-method", choices=METHODS, default=TREND,
                   help="full-year outlook for open months (blank actual): trend = budget x trailing actual/budget "
                        "ratio (default), run-rate = trailing average actual")
    p.add_argument("--trailing-months", type=int, default=DEFAULT_TRAILING, metavar="N",
                   help=f"closed months the outlook is based on (default {DEFAULT_TRAILING})")
    p.add_argument("--xlsx", metavar="PATH",
                   help="also save the report as an Excel workbook (summary, commentary, variances, and the "
                        "price / volume / mix and full-year outlook sheets when they apply)")
    p.add_argument("--llm", action="store_true", help="polish commentary with an LLM (needs OPENAI_API_KEY)")
    p.add_argument("--check-grounding", action="store_true",
                   help="verify every number in the commentary appears in the computed facts")
    a = p.parse_args(argv)
    if a.run_rate_months < 2:
        p.error("--run-rate-months must be at least 2")
    if a.trailing_months < 1:
        p.error("--trailing-months must be at least 1")
    rows = load_csv(a.csv)
    lines = compute_variances(rows, a.pct, a.abs)
    if not lines:
        p.error("no closed months: fill in actuals for at least one month")
    outlook = forecast_full_year(rows, a.forecast_method, a.trailing_months) if has_open_months(rows) else None
    text = generate_commentary(lines, use_llm=a.llm, run_rate_months=a.run_rate_months, outlook=outlook)
    print(text)
    if a.xlsx:
        from .excel import export_excel
        path = export_excel(lines, a.xlsx, run_rate_months=a.run_rate_months, outlook=outlook, commentary=text,
                            pct_threshold=a.pct, abs_threshold=a.abs)
        print(f"Saved Excel report to {path}", file=sys.stderr)
    if a.check_grounding:
        result = verify_grounding(text, lines, run_rate_months=a.run_rate_months, outlook=outlook)
        print(format_grounding(result), file=sys.stderr)
        if not result.passed:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
