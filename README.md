# AI Variance Analyst

[![CI](https://github.com/hrutishaa/ai-variance-analyst/actions/workflows/ci.yml/badge.svg)](https://github.com/hrutishaa/ai-variance-analyst/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**🔴 Live demo: https://hrutishaa.github.io/ai-variance-analyst/** (no sign-up, no API key; runs entirely in your browser)

An AI-assisted **budget vs actuals variance analyst** for FP&A and business analysts. Drop in a CSV of budget and actuals by department, account and month. You get:

- **$ and % variances** for every line, with the sign handled correctly (revenue over plan is *favorable*, expense over plan is *unfavorable*)
- **Materiality flags** using a configurable *% AND $* threshold, the usual FP&A rule, so small accounts don't flood the report
- **Run-rate vs timing detection:** a variance that stays material in the same direction for N+ consecutive months (default 2) is flagged as *run-rate* (re-forecast it); one that reverses or doesn't repeat is *timing*
- **Price / volume / mix** for revenue: add optional unit columns and each revenue variance is split into price, volume and mix effects that add up exactly to the variance
- **Full-year outlook (rolling forecast):** put the whole year's plan in the file, leave `actual` blank for months that haven't closed, and get YTD actuals + a forecast for the open months vs the full-year budget, per line item and for operating profit
- **Charts:** net profit impact by department, and monthly operating profit budget vs actual
- A **sortable, filterable variance table**
- **Plain-English commentary**, ready for a CFO: headline profit bridge, top material variances, likely drivers, and follow-ups
- **Numeric grounding check:** every dollar amount, percentage, unit count and streak length in the commentary is verified against the computed facts, so an LLM rewrite cannot slip in a figure that isn't in the report
- **Excel report** for the monthly business review: summary, commentary and every variance line as real numbers with $ / % formats, plus price / volume / mix and full-year outlook sheets when they apply (one click in the demo, `--xlsx` in the CLI)

> Month-end close usually ends with an analyst writing "Cloud hosting was $15K over budget due to…" forty times. This tool does the first draft in seconds, and every sentence can be traced back to a number.

## Architecture

```mermaid
flowchart LR
    CSV[Budget vs actuals CSV] --> L[load_csv<br/>schema + type validation]
    L --> V[compute_variances<br/>$ / % / favorable / material]
    V --> S[summarize + rollup<br/>profit bridge, by dept/account/month]
    V --> RR[detect_run_rate<br/>run-rate vs timing per line item]
    V --> PVM[decompose_pvm<br/>revenue price / volume / mix]
    L --> FC[forecast_full_year<br/>YTD actuals + open-month forecast]
    V --> C{generate_commentary}
    S --> C
    RR --> C
    PVM --> C
    FC --> C
    C -->|default| R[Rule-based narrative<br/>deterministic, auditable]
    C -->|use_llm=True + OPENAI_API_KEY| LLM[LLM rewrite<br/>grounded on rule-based facts]
    R --> OUT[CLI / web demo]
    LLM --> OUT
    OUT --> G[verify_grounding<br/>every number must be in the facts]
    OUT --> X[build_report + xlsx_bytes<br/>Excel workbook for the MBR]
```

The math lives in a tiny, dependency-free Python package (`variance_analyst/`) with pytest coverage. The live demo (`docs/`) is a static page that mirrors the same logic in JavaScript. CI checks that both use the same sample data, and parity tests run the price / volume / mix, full-year outlook, Excel export and numeric-grounding JavaScript under Node and compare them with Python.

**Why rule-based first?** Finance commentary has to be correct and auditable. The deterministic layer produces the facts. The optional LLM layer only rewrites them, its prompt says to use only numbers that appear in the facts, and if there's no key or the call fails it falls back to the deterministic text. `verify_grounding` then checks that promise: a figure that is not in the report is flagged, even if it is only a rounding or transposition away.

## Quickstart

```bash
git clone https://github.com/hrutishaa/ai-variance-analyst && cd ai-variance-analyst
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest                                               # 116 tests
python -m variance_analyst data/sample_budget_vs_actuals.csv --pct 0.10 --abs 5000 --run-rate-months 2
python -m variance_analyst data/sample_revenue_pvm.csv   # adds the price / volume / mix section
python -m variance_analyst data/sample_full_year.csv --forecast-method trend --trailing-months 3   # adds the full-year outlook
python -m variance_analyst data/sample_full_year.csv --xlsx mbr.xlsx   # also saves the Excel report
python -m variance_analyst data/sample_budget_vs_actuals.csv --check-grounding   # fail if commentary invents a number
python -m variance_analyst.evals                     # golden eval set: rule commentary + hallucination detection
```

Optional LLM polish (any OpenAI-compatible endpoint):

```bash
export OPENAI_API_KEY=...            # never commit keys
python -m variance_analyst data/sample_budget_vs_actuals.csv --llm
```

Run the web demo locally: `python -m http.server -d docs 8000`, then open http://localhost:8000.

### Use as a library

```python
from variance_analyst import load_csv, compute_variances, generate_commentary
lines = compute_variances(load_csv("my_bva.csv"), pct_threshold=0.08, abs_threshold=10_000)
print(generate_commentary(lines))

from variance_analyst import detect_run_rate
for p in detect_run_rate(lines, min_months=2):
    if p.pattern == "run-rate":
        print(p.department, p.account, p.streak, "months", p.streak_variance)

from variance_analyst import decompose_pvm   # needs budget_units / actual_units columns
for g in decompose_pvm(lines):               # by_month=True for one bridge per month
    print(g.department, g.price_effect, g.volume_effect, g.mix_effect)

from variance_analyst import forecast_full_year     # rows with a blank actual are open months
rows = load_csv("data/sample_full_year.csv")
o = forecast_full_year(rows, method="trend", trailing_months=3)
print(o.profit_budget, o.profit_outlook, [(l.account, l.variance) for l in o.lines[:3]])

from variance_analyst import export_excel           # same workbook as the demo's Download Excel button
export_excel(compute_variances(rows), "mbr.xlsx", outlook=o, pct_threshold=0.10, abs_threshold=5_000)

from variance_analyst import verify_grounding       # every figure in the commentary must be in the facts
result = verify_grounding(generate_commentary(compute_variances(rows), outlook=o), compute_variances(rows), outlook=o)
print(result.passed, result.grounding_rate, [c.raw for c in result.ungrounded_claims])
```

## Run-rate vs timing

Month-end reviews spend most of their time on one question: *will this variance come back next month?* `detect_run_rate` answers it per line item (department + account), as of the latest month in the file:

| pattern | rule | what to do |
|---|---|---|
| `run-rate` | material **and** same direction for N+ consecutive months ending at the latest month (`--run-rate-months`, default 2) | treat it as the new baseline and re-forecast |
| `timing` | material at least once, but it reversed, didn't repeat, or is new this month | confirm phasing with the budget owner; expect it to unwind |
| `none` | never material | nothing |

A non-material month, a sign flip, or a month missing for that line breaks the streak. On the sample data it flags the Engineering cloud spike (unfavorable 4 months running, $52.7K cumulative) and the Subscription Revenue miss (2 months running) as run-rate, and the one-off contractor and paid-marketing spikes as timing. Commentary output:

```
Run-rate vs timing (material in the same direction for 2+ consecutive months through 2026-06):
- Sales Subscription Revenue: unfavorable for 2 months running (2026-05 to 2026-06, $237.9K cumulative); likely run-rate, consider re-forecast.
- Engineering Cloud Hosting: unfavorable for 4 months running (2026-03 to 2026-06, $52.7K cumulative); likely run-rate, consider re-forecast.
- Timing (did not repeat): Engineering Salaries (2026-04), Marketing Paid Marketing (2026-04), Engineering Contractors (2026-02). Likely phasing; confirm with budget owners.
- New in 2026-06: Sales Professional Services Revenue, Marketing Events. Watch next month; a repeat makes it run-rate.
```

The web demo shows the same result as a *Run-rate items* KPI, a sortable *Pattern* column (`run-rate ×N` / `timing`) and an adjustable *Run-rate months* control.

## Price / volume / mix

Revenue that lands on plan can still hide problems: more units sold at a lower price, or growth that came from the cheapest product. Add `budget_units` and `actual_units` to revenue rows (seats, licenses, hours; leave them blank on expense rows) and `decompose_pvm` splits each revenue variance into three effects. Every line item is a product and products in the same department form a group, so keep comparable products (counted in the same unit) in one department.

| effect | formula (per product *i*; B = budget, A = actual, Q = units, P = $ / units) | answers |
|---|---|---|
| price | (AP<sub>i</sub> − BP<sub>i</sub>) × AQ<sub>i</sub> | did we sell cheaper or dearer than plan? |
| volume | (AQ<sub>total</sub> − BQ<sub>total</sub>) × BMix<sub>i</sub> × BP<sub>i</sub> | did we sell more or fewer units in total? |
| mix | (AQ<sub>i</sub> − AQ<sub>total</sub> × BMix<sub>i</sub>) × BP<sub>i</sub> | did the blend shift toward cheaper or pricier products? |

Price + volume + mix equals actual − budget exactly, per product and per group (the tests check this). New products (no budget units) show up as mix, not price. A product with no actual units has no price effect. A line with dollars but zero units is rejected because its price is undefined.

On the product-level sample (`data/sample_revenue_pvm.csv`), subscription revenue is only +$13.6K vs plan, but the bridge shows why: volume +$125.5K, price −$40.1K (Pro plan discount from April) and mix −$71.8K (growth came mostly from the Starter plan). Commentary output:

```
Price / volume / mix (revenue lines with units, 2026-01 to 2026-06):
- Services: revenue $468.0K vs budget $486.0K (-$18.0K). Price +$36.0K, volume -$54.0K, mix $0. Largest effect: volume (2,400 units sold vs 2,700 budget).
- Subscriptions: revenue $1.98M vs budget $1.97M (+$13.6K). Price -$40.1K, volume +$125.5K, mix -$71.8K. Largest effect: volume (25,132 units sold vs 23,625 budget).
```

In the web demo, click **Load price/volume/mix sample** (or upload a CSV with unit columns) to get a budget → price → volume → mix → actual bridge chart and a product table with units and average prices.

## Full-year outlook

After the close, the next question is *where will the year land?* Add the rest of the year's budget as rows with a blank `actual` (open months) and `forecast_full_year` builds a rolling forecast per line item:

**full-year outlook = YTD actuals (closed months) + forecast for the open months**

| method | open-month forecast | use when |
|---|---|---|
| `trend` (default) | open-month budget × (actual ÷ budget over the last N closed months) | the plan's phasing (growth, seasonality) is right but the level is off |
| `run-rate` | average actual of the last N closed months, every open month | the line is flat and the plan's growth isn't happening |

N is `--trailing-months` (default 3). If an item's trailing budget is 0, `trend` falls back to `run-rate`. An item with no actuals yet stays at budget. Open months must come after the latest closed month, so a blank actual in the middle of closed months is rejected instead of being silently treated as a forecast. Variance math, run-rate detection and price / volume / mix only use closed months, so adding the plan rows doesn't change the rest of the report.

On `data/sample_full_year.csv` (the main sample plus the Jul–Dec 2026 budget), the trend method gives:

```
Full-year outlook (trend method: open-month budget x last 3 months' actual/budget ratio; actuals through 2026-06, forecast 2026-07 to 2026-12):
- Operating profit outlook $2.12M vs full-year budget $2.94M (-$820.5K): -$252.1K already in YTD actuals, -$568.4K from the open months.
- Revenue outlook $12.09M vs $12.75M budget (-$659.8K); expenses $9.96M vs $9.80M (+$160.7K).
- Sales Subscription Revenue: $786.3K unfavorable for the year (running at 90.4% of plan over the last 3 months).
- Engineering Cloud Hosting: $132.3K unfavorable for the year (running at 123.6% of plan over the last 3 months).
- Sales Professional Services Revenue: $126.5K favorable for the year (running at 111.0% of plan over the last 3 months).
```

With `--forecast-method run-rate` the profit outlook is $2.05M (−$895.7K vs budget), because a flat run rate also drops the growth phased into the H2 revenue budget.

In the web demo, click **Load full-year sample** (or upload a CSV with blank actuals) to get a *Full-year profit outlook* KPI and a card with monthly operating profit (budget, actual, forecast) and a line-item table (YTD actual / budget, FY budget, FY outlook, basis). *Forecast method* and *Trailing months* controls recompute it live, and the department filter applies.

## Excel report

The commentary is only half of the month-end pack; the other half is a spreadsheet someone can filter and paste into the MBR deck. `export_excel` (or `--xlsx PATH` in the CLI, or **Download Excel report** in the demo) writes one workbook:

| sheet | what's on it |
|---|---|
| Summary | months covered, thresholds, revenue / expenses / operating profit (budget, actual, variance, %, F/U), material and run-rate counts, and the full-year outlook when there is one |
| Commentary | the narrative, one paragraph or bullet per row |
| Variances | every closed line: budget, actual, $ and % variance as numbers (not text), F/U, material, run-rate / timing and months running, with a frozen header and a filter |
| Price-volume-mix | only when the CSV has unit columns: each group and product with units, average price and the price / volume / mix bridge |
| Full-year outlook | only when the CSV has open months: YTD, remaining budget vs forecast, FY outlook, basis and trend ratio per line, operating profit, and monthly profit |

It's written with the standard library (zipfile + a few XML files), so the package still has no dependencies, and the same input always gives the same bytes. In the browser, `docs/xlsx.js` builds the identical workbook (a test checks every sheet matches the Python file byte for byte on all three samples), so nothing is uploaded. Text cells are stored as plain strings, never formulas, so an account named `=HYPERLINK(...)` stays text. openpyxl is only a dev dependency, used by one test to check a real reader opens the file.

## Numeric grounding

The LLM rewrite is useful only if it cannot invent a number. `verify_grounding` extracts dollar amounts (`$1.2M`, `-$820.5K`, `$12,345`), percentages, unit counts and streak lengths from the commentary and matches each one to the computed report: totals, every line's budget / actual / variance, run-rate streaks, price / volume / mix figures and the full-year outlook when those sections apply. Display rounding is allowed (`$1,234,567` matches `$1.23M` and `$1.2M`); dates, quarters and list markers are ignored. `-$45.2K` and `$45.2K unfavorable` both match the same fact.

```bash
python -m variance_analyst data/sample_budget_vs_actuals.csv --check-grounding
python -m variance_analyst.evals          # exits 0 only if rule commentary is 100% grounded and F1 >= 0.95
python -m variance_analyst.evals --json
```

The golden eval set covers the three sample CSVs: rule-based commentary (must pass with zero ungrounded claims), LLM-style paraphrases that only restate real figures, and adversarial cases (invented dollar, wrong percentage, transposed digits, fabricated streak, invented mix, invented outlook). In the web demo the Commentary card shows *Grounded: N/N numbers verified*; open *Verify custom / LLM commentary* to paste a rewrite or click *Try hallucinated example* and see the invented figure highlighted.

## CSV format

| column | example | notes |
|---|---|---|
| month | 2026-03 | any sortable label (`YYYY-MM` recommended so run-rate streaks order correctly) |
| department | Engineering | |
| account | Cloud Hosting | keywords drive the "likely driver" hints |
| account_type | expense | `revenue` or `expense` |
| budget | 48000 | thousands separators allowed |
| actual | 63360 | leave blank for open months (plan only) to get the full-year outlook |
| budget_units | 1200 | optional, with `actual_units`: units for price / volume / mix (revenue rows; blank elsewhere) |
| actual_units | 1190 | optional |

The sample data (`data/sample_budget_vs_actuals.csv`) is synthetic: a SaaS company in H1 2026, 4 departments and 90 lines, with realistic shocks built in: a cloud cost spike that persists (run-rate), a two-month subscription revenue miss, one-off contractor and campaign spikes (timing), and a hiring slip.

`data/sample_full_year.csv` is the main sample plus the Jul–Dec 2026 budget (same phasing: each month adds 2% of the January budget) with blank actuals, 180 lines in total.

`data/sample_revenue_pvm.csv` is a second synthetic file: 3 subscription plans (seats), an implementation service (hours) and 2 expense lines over H1 2026, with a Pro plan discount, Starter-heavy growth and fewer service hours at a higher rate built in.

## Project layout

```
variance_analyst/   core.py (math), runrate.py (run-rate vs timing), pvm.py (price / volume / mix), forecast.py (full-year outlook), commentary.py (narrative + optional LLM), grounding.py (numeric grounding), evals.py (golden eval set), excel.py (.xlsx report), cli.py
tests/              pytest suite (variance math, materiality, validation, run-rate streaks, price/volume/mix, full-year outlook, Excel export, numeric grounding, JS parity, commentary, CLI)
data/               synthetic sample datasets
docs/               static live demo (GitHub Pages); pvm.js, forecast.js, xlsx.js and grounding.js hold the price / volume / mix, full-year outlook, Excel export and numeric-grounding logic
```

See [ROADMAP.md](ROADMAP.md) for what's next.

## License

MIT © 2026 Hrutishaa Nanduti
