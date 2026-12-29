# Roadmap

## v0.1: MVP ✅
- [x] Variance math with favorable/unfavorable sign logic and a %+$ materiality rule
- [x] Rule-based commentary with likely-driver hints
- [x] Optional LLM rewrite grounded on the computed facts
- [x] CLI, pytest suite, CI on Python 3.10–3.12
- [x] Live in-browser demo on GitHub Pages (upload CSV, thresholds, charts, sortable table)

## v0.2: Run-rate detection ✅
- [x] Run-rate detection: flag variances that stay material in the same direction for 2+ consecutive months (configurable) as "run-rate" vs one-off "timing", with streak length, in the package, CLI, commentary and web demo

## v0.3: Price / volume / mix ✅
- [x] Price / volume / mix decomposition for revenue lines (optional `budget_units` / `actual_units` columns; price = $ / units), exact bridge (price + volume + mix = variance), in the package, commentary, CLI and web demo (bridge chart + product table), with a product-level sample

## v0.4: Full-year outlook ✅
- [x] Rolling forecast: blank actual = open month; full-year outlook = YTD actuals + open months re-forecast from the trailing trend (`trend`: budget × trailing actual/budget ratio, or flat `run-rate`), per line item and for operating profit, in the package, commentary, CLI and web demo (outlook KPI, monthly budget/actual/forecast chart, line-item table), with a full-year sample and a Node parity test

## v0.5: Excel report ✅
- [x] Export the report to Excel (.xlsx) for the monthly business review: Summary, Commentary and Variances sheets, plus Price-volume-mix and Full-year outlook sheets when they apply; `export_excel` / `--xlsx` in the package and CLI, a *Download Excel report* button in the web demo built client-side by `docs/xlsx.js`, no new runtime dependency, and a Node parity test that checks both write the same file

## Next
- [ ] PowerPoint export: a few MBR slides (profit bridge, top variances, outlook) from the same report
- [ ] Bring-your-own-key LLM mode in the web demo (key kept only in browser memory)
- [ ] LLM eval set: check the generated commentary never states a number that isn't in the facts
- [ ] Pyodide build so the browser runs the exact Python package instead of the JS mirror
- [x] Variance waterfall chart (budget profit → actual profit): operating-profit bridge by line item, department or account, for the whole period or one closed month; remaining drivers combined into one bar; package, CLI, web demo and SVG export
