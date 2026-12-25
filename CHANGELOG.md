# Changelog

## 0.5.1 (2026-12-25)
### Added
- Numeric grounding verifier (`variance_analyst/grounding.py`): extracts dollar amounts, percentages, unit counts and streak counts from commentary and checks each one against the computed variance report (totals, every line, run-rate streaks, price / volume / mix and full-year outlook when present). Matching allows display rounding (`$1,234,567` ↔ `$1.23M`) and unsigned amounts written as favorable / unfavorable. `verify_grounding` returns a `GroundingResult` with spans so callers can highlight ungrounded figures.
- Golden eval suite (`python -m variance_analyst.evals`, `--json`): rule-based commentary on all three samples must be fully grounded; paraphrases must pass; invented dollars, wrong percentages, transposed digits, fabricated streaks, invented mix and invented outlook figures must be caught. CI fails unless rule-based grounding is 100% and hallucination-detection F1 is at least 0.95.
- CLI flag `--check-grounding`: prints a verification line on stderr and exits non-zero if the commentary contains a number that is not in the facts. Existing flags and stdout are unchanged when the flag is omitted.
- Web demo: Numeric Grounding badge on the commentary card, plus a *Verify custom / LLM commentary* drawer with a *Try hallucinated example* button. Logic lives in `docs/grounding.js`.
- Tests for extraction, rounding, sign handling, PVM / outlook facts, the CLI flag, eval metrics, and Node parity against `docs/grounding.js`.

## 0.5.0 (2026-12-15)
### Added
- Excel export (`variance_analyst/excel.py`): `export_excel()`, `build_report()` and `xlsx_bytes()` write the report as an .xlsx workbook with Summary, Commentary and Variances sheets, plus Price-volume-mix and Full-year outlook sheets when the data has units or open months. Amounts and percentages are numeric cells with $ / % formats; the Variances sheet has a frozen header and a filter. Built with the standard library only, and the output is deterministic.
- CLI flag `--xlsx PATH`: prints the commentary as before and also saves the workbook.
- Web demo: *Download Excel report* button. `docs/xlsx.js` builds the same workbook in the browser (small stored zip with CRC-32, no library), using the current filters, thresholds and forecast settings.
- 23 tests: sheet layout and tie-outs on all three samples, run-rate / timing columns, escaping (text that looks like a formula stays text), control characters, deterministic output, number formatting, an openpyxl round-trip, the CLI flag, and a parity test that runs `docs/xlsx.js` under Node and checks every file in the workbook matches Python's.

### Changed
- `openpyxl` added to the `dev` extra (tests only; the package still has no runtime dependencies).
- CI smoke-tests `--xlsx` on the full-year sample.

## 0.4.0 (2026-12-07)
### Added
- `forecast_full_year()` (`variance_analyst/forecast.py`): rolling forecast for months that haven't closed. Rows with a blank `actual` are open months; each line item's full-year outlook is YTD actuals + a forecast for its open months, compared with the full-year budget. Methods: `trend` (open-month budget × trailing actual/budget ratio, default) and `run-rate` (trailing average actual), over the last N closed months (default 3). Zero trailing budget falls back to run-rate; items with no actuals stay at budget; a blank actual before the latest closed month is rejected.
- Commentary section "Full-year outlook": operating profit outlook vs full-year budget split into YTD and open-month parts, revenue and expense outlook, and the 3 largest full-year gaps with their trailing ratio. Appears when the CSV has open months.
- CLI flags `--forecast-method trend|run-rate` and `--trailing-months N`.
- Web demo: *Load full-year sample* button, *Forecast method* and *Trailing months* controls, a *Full-year profit outlook* KPI and a *Full-year outlook* card (monthly operating profit budget / actual / forecast chart and a line-item table). Logic lives in `docs/forecast.js`.
- New sample `data/sample_full_year.csv`: the main sample plus the Jul–Dec 2026 budget with blank actuals.
- 17 tests: trend and run-rate math, trailing window, fallbacks, layout validation, sample tie-outs, commentary and CLI, and a parity test that runs `docs/forecast.js` under Node and compares it with Python.

### Changed
- `load_csv` accepts a blank `actual` (open month; unit columns are ignored on that row) and `compute_variances` skips open months, so variances, run-rate and price / volume / mix only use closed months.
- CI checks the full-year sample is the same file in `data/` and `docs/`, and smoke-tests the CLI on it.

## 0.3.0 (2026-11-23)
### Added
- `decompose_pvm()` (`variance_analyst/pvm.py`): splits each department's revenue variance into **price**, **volume** and **mix** effects using optional `budget_units` / `actual_units` columns (average price = $ / units). The three effects add up exactly to actual − budget, per product and per group. Whole-period by default, or `by_month=True`.
- Edge cases handled: new products (no budget units) land in mix, not price; discontinued products have no price effect; a group with no budget units is all volume; $ with zero units, negative units, half-filled unit pairs and a lone unit column are rejected with a clear error.
- Commentary section "Price / volume / mix" with each group's bridge and its largest effect explained (price per unit, units sold, or unit share). Appears automatically when the CSV has unit columns, so the CLI prints it too.
- Web demo: *Revenue price / volume / mix* card with a budget → price → volume → mix → actual bridge chart and a product table (units, average price, effects), plus a *Load price/volume/mix sample* button. Logic lives in `docs/pvm.js`.
- New synthetic sample `data/sample_revenue_pvm.csv` (3 subscription plans, an implementation service and 2 unit-less expense lines over 6 months).
- 19 tests: textbook price / volume / mix cases, the exact-sum check on the sample (whole period and monthly), edge cases, CSV validation, commentary and CLI, and a parity test that runs `docs/pvm.js` under Node and compares it with the Python results.

### Changed
- CI also checks the PVM sample is the same file in `data/` and `docs/`, and smoke-tests the CLI on it.

## 0.2.0 (2026-11-16)
### Added
- `detect_run_rate()` and `run_lengths()` (`variance_analyst/runrate.py`): classify each line item as `run-rate`, `timing` or `none` from its streak of material, same-direction months ending at the latest month. Non-material months, sign flips and missing months break a streak.
- Commentary section "Run-rate vs timing" with streak length, date range and cumulative variance, plus timing items and new-this-month items to watch.
- CLI flag `--run-rate-months N` (default 2, minimum 2).
- Web demo: *Run-rate months* control, *Run-rate items* KPI and a sortable *Pattern* column (`run-rate ×N` / `timing`), mirroring the Python logic.
- 23 tests covering streaks, sign flips, non-material and missing months, single-month data, zero budget, duplicates and the CLI flag.

### Changed
- Sample data: the March cloud hosting spike now persists through June and the subscription revenue miss repeats in June, so the sample shows both run-rate and timing variances.

## 0.1.0 (2026-10-28)
- MVP: variance math with favorable/unfavorable logic, %+$ materiality, rule-based commentary with optional LLM rewrite, CLI, pytest suite, CI and live demo.
