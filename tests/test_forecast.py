import json
import shutil
import subprocess
from pathlib import Path

import pytest

from variance_analyst import compute_variances, forecast_full_year, generate_commentary, load_csv, summarize
from variance_analyst.cli import main

ROOT = Path(__file__).resolve().parents[1]
FY_SAMPLE = ROOT / "data" / "sample_full_year.csv"
MAIN_SAMPLE = ROOT / "data" / "sample_budget_vs_actuals.csv"
HDR = "month,department,account,account_type,budget,actual\n"


def rows(body):
    return load_csv(HDR + body)


def item(outlook, account):
    (l,) = [l for l in outlook.lines if l.account == account]
    return l


# Cloud: 3 closed months running 20% over plan, 2 open months.
CLOUD = ("2026-01,Eng,Cloud,expense,100,120\n2026-02,Eng,Cloud,expense,100,120\n"
         "2026-03,Eng,Cloud,expense,100,120\n2026-04,Eng,Cloud,expense,200,\n2026-05,Eng,Cloud,expense,300,\n")


def test_blank_actual_is_an_open_month_and_has_no_variance():
    rs = rows(CLOUD)
    assert [r["actual"] for r in rs][-2:] == [None, None]
    assert [l.month for l in compute_variances(rs)] == ["2026-01", "2026-02", "2026-03"]


def test_trend_scales_open_budget_by_trailing_ratio():
    l = item(forecast_full_year(rows(CLOUD)), "Cloud")
    assert l.basis == "trend" and l.ratio == pytest.approx(1.2)
    assert l.remaining_forecast == pytest.approx(1.2 * (200 + 300))
    assert (l.ytd_actual, l.fy_budget) == (360, 800)
    assert l.fy_outlook == pytest.approx(360 + 600) and l.variance == pytest.approx(160)
    assert not l.favorable  # expense over plan


def test_run_rate_repeats_trailing_average():
    l = item(forecast_full_year(rows(CLOUD), method="run-rate"), "Cloud")
    assert l.basis == "run-rate" and l.ratio is None
    assert l.remaining_forecast == pytest.approx(2 * 120)


def test_trailing_window_uses_only_the_last_n_closed_months():
    body = ("2026-01,S,Subs,revenue,100,50\n2026-02,S,Subs,revenue,100,110\n2026-03,S,Subs,revenue,100,130\n"
            "2026-04,S,Subs,revenue,100,\n")
    assert item(forecast_full_year(rows(body), trailing_months=2), "Subs").ratio == pytest.approx(1.2)
    assert item(forecast_full_year(rows(body), trailing_months=3), "Subs").ratio == pytest.approx(290 / 300)
    l = item(forecast_full_year(rows(body), trailing_months=2), "Subs")
    assert l.favorable and l.variance == pytest.approx(290 + 120 - 400)


def test_zero_trailing_budget_falls_back_to_run_rate():
    body = "2026-01,Eng,New Tool,expense,0,900\n2026-02,Eng,New Tool,expense,0,\n"
    l = item(forecast_full_year(rows(body)), "New Tool")
    assert l.basis == "run-rate" and l.remaining_forecast == 900


def test_item_with_no_actuals_yet_keeps_budget():
    body = CLOUD + "2026-04,G&A,Rent,expense,500,\n"
    l = item(forecast_full_year(rows(body)), "Rent")
    assert l.basis == "budget" and l.fy_outlook == 500 and l.variance == 0 and l.closed_months == 0


def test_duplicate_rows_for_a_month_are_summed():
    l = item(forecast_full_year(rows(CLOUD + "2026-01,Eng,Cloud,expense,100,100\n")), "Cloud")
    assert l.ytd_budget == 400 and l.ytd_actual == 460


@pytest.mark.parametrize("body,msg", [
    ("2026-01,S,Subs,revenue,100,\n2026-02,S,Subs,revenue,100,90\n", "open months must come after"),
    ("2026-01,S,Subs,revenue,100,90\n", "no open months"),
    ("2026-01,S,Subs,revenue,100,\n", "no closed months"),
])
def test_invalid_layouts_rejected(body, msg):
    with pytest.raises(ValueError, match=msg):
        forecast_full_year(rows(body))


def test_bad_method_and_trailing_rejected():
    with pytest.raises(ValueError, match="method"):
        forecast_full_year(rows(CLOUD), method="linear")
    with pytest.raises(ValueError, match="trailing"):
        forecast_full_year(rows(CLOUD), trailing_months=0)


def test_open_rows_ignore_unit_columns():
    rs = load_csv("month,department,account,account_type,budget,actual,budget_units,actual_units\n"
                  "2026-01,S,Pro,revenue,1000,900,10,9\n2026-02,S,Pro,revenue,1000,,10,\n")
    assert rs[1]["actual"] is None and rs[1]["budget_units"] is None


def test_sample_outlook_totals_tie_out():
    rs = load_csv(FY_SAMPLE)
    o = forecast_full_year(rs)
    assert o.through == "2026-06" and o.open_months == tuple(f"2026-{m:02d}" for m in range(7, 13))
    assert len(o.lines) == 15
    for l in o.lines:
        assert l.fy_outlook == pytest.approx(l.ytd_actual + l.remaining_forecast)
        assert (l.closed_months, l.open_months) == (6, 6)
    s = summarize(compute_variances(rs))
    assert o.ytd_profit_variance == pytest.approx(s["profit_variance"])
    assert o.profit_budget == pytest.approx(2_943_640)
    closed = sum(m["actual_profit"] for m in o.months if m["actual_profit"] is not None)
    fc = sum(m["forecast_profit"] for m in o.months if m["forecast_profit"] is not None)
    assert closed + fc == pytest.approx(o.profit_outlook)
    top = o.lines[0]
    assert (top.account, top.favorable) == ("Subscription Revenue", False)


def test_full_year_sample_has_same_closed_months_as_main_sample():
    full, main_ = (compute_variances(load_csv(p)) for p in (FY_SAMPLE, MAIN_SAMPLE))
    assert full == main_
    assert generate_commentary(full) == generate_commentary(main_)


def test_commentary_and_cli_include_outlook(capsys):
    rs = load_csv(FY_SAMPLE)
    text = generate_commentary(compute_variances(rs), outlook=forecast_full_year(rs))
    assert "Full-year outlook (trend method" in text and "forecast 2026-07 to 2026-12" in text
    assert "- Sales Subscription Revenue:" in text and "unfavorable for the year" in text
    main([str(FY_SAMPLE), "--forecast-method", "run-rate", "--trailing-months", "2"])
    out = capsys.readouterr().out
    assert "Full-year outlook (run-rate method: average of the last 2 months' actuals" in out
    main([str(MAIN_SAMPLE)])
    assert "Full-year outlook" not in capsys.readouterr().out


def test_cli_rejects_trailing_below_one():
    with pytest.raises(SystemExit):
        main([str(FY_SAMPLE), "--trailing-months", "0"])


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_web_demo_js_matches_python(tmp_path):
    rs = load_csv(FY_SAMPLE)
    data = tmp_path / "rows.json"
    data.write_text(json.dumps(rs))
    js = json.loads(subprocess.run(["node", str(ROOT / "tests" / "forecast_parity.js"), str(data)],
                                   capture_output=True, text=True, check=True).stdout)
    for key, method, n in (("trend", "trend", 3), ("runrate", "run-rate", 3), ("trend1", "trend", 1)):
        py, j = forecast_full_year(rs, method, n).to_dict(), js[key]
        assert j["through"] == py["through"] and j["open_months"] == list(py["open_months"])
        for k in ("profit_budget", "profit_outlook", "profit_variance", "ytd_profit_variance", "revenue_outlook",
                  "expense_outlook"):
            assert j[k] == pytest.approx(py[k], abs=1e-6)
        assert [(l["department"], l["account"], l["basis"]) for l in j["lines"]] == \
               [(l["department"], l["account"], l["basis"]) for l in py["lines"]]
        for a, b in zip(j["lines"], py["lines"]):
            assert a["fy_outlook"] == pytest.approx(b["fy_outlook"], abs=1e-6)
            assert a["favorable"] == b["favorable"]
        for a, b in zip(j["months"], py["months"]):
            assert a["month"] == b["month"]
            for k in ("budget_profit", "actual_profit", "forecast_profit"):
                assert (a[k] is None) == (b[k] is None)
                if b[k] is not None:
                    assert a[k] == pytest.approx(b[k], abs=1e-6)
