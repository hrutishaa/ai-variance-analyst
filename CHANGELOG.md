# Changelog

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
