import json
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from variance_analyst import build_waterfall, compute_variances, export_waterfall, load_csv, summarize, waterfall_svg
from variance_analyst.cli import main
from variance_analyst.waterfall import format_money, format_waterfall

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "data" / "sample_budget_vs_actuals.csv"
SAMPLES = [MAIN, ROOT / "data" / "sample_full_year.csv", ROOT / "data" / "sample_revenue_pvm.csv"]
HDR = "month,department,account,account_type,budget,actual\n"


def csv(body):
    return HDR + body


def make(body, **kw):
    return build_waterfall(compute_variances(load_csv(csv(body))), **kw)


def check_ties(lines, w):
    s = summarize(lines)
    steps = w["steps"]
    assert steps[0]["kind"] == "budget" and steps[-1]["kind"] == "actual"
    assert steps[0]["value"] == pytest.approx(s["profit_budget"])
    assert steps[-1]["value"] == pytest.approx(s["profit_actual"])
    middle = steps[1:-1]
    assert sum(x["value"] for x in middle) == pytest.approx(s["profit_variance"], abs=1e-6)
    running = s["profit_budget"]
    for x in middle:
        assert x["start"] == pytest.approx(running, abs=1e-6)
        running += x["value"]
        assert x["end"] == pytest.approx(running, abs=1e-6)
    assert running == pytest.approx(s["profit_actual"], abs=1e-6)
    assert w["favorable_total"] + w["unfavorable_total"] == pytest.approx(s["profit_variance"], abs=1e-6)


@pytest.mark.parametrize("sample", SAMPLES, ids=lambda p: p.name)
@pytest.mark.parametrize("by", ["line", "department", "account"])
def test_samples_tie_budget_to_actual(sample, by):
    lines = compute_variances(load_csv(sample))
    check_ties(lines, build_waterfall(lines, by=by))


def test_expense_and_revenue_signs():
    w = make("2026-01,Sales,Revenue,revenue,1000,900\n"
             "2026-01,Ops,Cloud,expense,200,260\n"
             "2026-01,Ops,Rent,expense,300,250\n")
    drivers = {s["label"]: (s["kind"], s["value"]) for s in w["steps"][1:-1]}
    assert drivers == {"Rent": ("increase", 50), "Revenue": ("decrease", -100), "Cloud": ("decrease", -60)}
    assert [s["label"] for s in w["steps"]] == ["Budget profit", "Rent", "Revenue", "Cloud", "Actual profit"]


def test_remaining_drivers_are_combined_and_immaterial_lines_count():
    lines = compute_variances(load_csv(csv(
        "2026-01,A,One,revenue,1000,2000\n"
        "2026-01,A,Two,revenue,1000,1500\n"
        "2026-01,A,Three,expense,100,110\n"
        "2026-01,A,Four,expense,100,95\n")), pct_threshold=0.9, abs_threshold=100000)
    w = build_waterfall(lines, top=2)
    assert [s["label"] for s in w["steps"]] == ["Budget profit", "One", "Two", "Other items", "Actual profit"]
    other = w["steps"][-2]
    assert (other["value"], other["count"]) == (-5, 2)
    check_ties(lines, w)


def test_single_leftover_keeps_its_name_and_all_mode_shows_everything():
    lines = compute_variances(load_csv(csv(
        "2026-01,A,One,revenue,0,300\n2026-01,A,Two,revenue,0,200\n2026-01,A,Three,revenue,0,100\n")))
    assert [s["label"] for s in build_waterfall(lines, top=2)["steps"][1:-1]] == ["One", "Two", "Three"]
    many = compute_variances(load_csv(MAIN))
    assert len(build_waterfall(many)["steps"]) == 9
    assert len(build_waterfall(many, top=None)["steps"]) == 17


def test_months_aggregate_and_offsetting_changes_cancel():
    body = ("2026-01,A,Travel,expense,100,180\n"
            "2026-02,A,Travel,expense,100,20\n"
            "2026-02,B,Sales,revenue,100,130\n")
    w = make(body)
    assert [s["label"] for s in w["steps"]] == ["Budget profit", "Sales", "Actual profit"]
    jan = make(body, month="2026-01")
    assert jan["period"] == "2026-01"
    assert jan["steps"][1]["value"] == -80
    assert jan["profit_budget"] == -100


def test_open_months_are_excluded():
    main_lines = compute_variances(load_csv(MAIN))
    fy = compute_variances(load_csv(SAMPLES[1]))
    assert build_waterfall(fy) == build_waterfall(main_lines)
    with pytest.raises(ValueError, match="no closed actuals"):
        build_waterfall(fy, month="2026-12")


def test_grouping_by_account_separates_revenue_from_expense():
    body = ("2026-01,A,Services,revenue,100,150\n"
            "2026-01,B,Services,revenue,100,120\n"
            "2026-01,B,Services,expense,100,140\n")
    accounts = make(body, by="account")["steps"][1:-1]
    assert [(s["label"], s["detail"], s["value"]) for s in accounts] == [
        ("Services", "revenue", 70), ("Services", "expense", -40)]
    lines = make(body, by="line")["steps"][1:-1]
    assert {s["detail"] for s in lines} == {"A", "B · revenue", "B · expense"}
    depts = make(body, by="department")["steps"][1:-1]
    assert {s["label"]: s["value"] for s in depts} == {"A": 50, "B": -20}


def test_department_grouping_agrees_with_existing_rollup():
    from variance_analyst import rollup
    lines = compute_variances(load_csv(MAIN))
    w = build_waterfall(lines, by="department", top=None)
    actual = {s["label"]: s["value"] for s in w["steps"][1:-1]}
    assert actual == pytest.approx({r["department"]: r["net_impact"] for r in rollup(lines)})


@pytest.mark.parametrize("kw,msg", [
    ({"by": "month"}, "grouping"),
    ({"top": 0}, "positive integer"),
    ({"top": -1}, "positive integer"),
    ({"top": 1.5}, "positive integer"),
    ({"top": True}, "positive integer"),
    ({"month": "2027-01"}, "no closed actuals"),
])
def test_invalid_options(kw, msg):
    with pytest.raises(ValueError, match=msg):
        build_waterfall(compute_variances(load_csv(MAIN)), **kw)


def test_empty_input_rejected():
    with pytest.raises(ValueError, match="no closed months"):
        build_waterfall([])


NS = {"s": "http://www.w3.org/2000/svg"}


@pytest.mark.parametrize("body", [
    "2026-01,A,Revenue,revenue,0,0\n",
    "2026-01,A,Revenue,revenue,100,100\n",
    "2026-01,A,Cost,expense,500,800\n",
    "2026-01,A,Revenue,revenue,100,-200\n",
    "2026-01,A,Revenue,revenue,1000000,999990\n",
])
@pytest.mark.parametrize("zoom", [True, False])
def test_svg_handles_zero_and_negative_profit(body, zoom):
    w = make(body)
    root = ET.fromstring(waterfall_svg(w, zoom=zoom))
    bars = root.findall("s:g/s:rect", NS)
    assert len(bars) == len(w["steps"])
    for b in bars:
        y, h = float(b.attrib["y"]), float(b.attrib["height"])
        assert h >= 0 and 111.9 <= y <= 386.1 and y + h <= 386.1
    assert "nan" not in waterfall_svg(w, zoom=zoom).lower()


def test_axis_note_and_export(tmp_path):
    w = build_waterfall(compute_variances(load_csv(MAIN)))
    assert "Axis starts at" in waterfall_svg(w)
    assert "Axis includes zero" in waterfall_svg(w, zoom=False)
    p = export_waterfall(w, tmp_path / "bridge.svg")
    assert p.read_text(encoding="utf-8") == waterfall_svg(w)


def test_svg_escapes_customer_labels():
    w = make('2026-01,"<script>alert(1)</script>","R&D ""Lab"" \x01",revenue,100,200\n')
    svg = waterfall_svg(w)
    root = ET.fromstring(svg)
    assert "<script>" not in svg
    assert root.find(".//script") is None
    assert "R&amp;D" in svg
    assert "\x01" not in svg


def test_money_format_boundaries():
    assert [format_money(x) for x in [0, 0.2, -0.2, 999, 999.6, 1000, 999949, 999950, -1250000, 2e9]] == [
        "$0", "$0", "$0", "$999", "$1.0K", "$1.0K", "$999.9K", "$1.00M", "-$1.25M", "$2.0B"]


def test_cli_waterfall_is_optional(capsys, tmp_path):
    main([str(MAIN)])
    default = capsys.readouterr()
    assert "Operating profit waterfall" not in default.out
    p = tmp_path / "bridge.svg"
    main([str(MAIN), "--waterfall", "--waterfall-svg", str(p), "--waterfall-by", "department",
          "--waterfall-month", "2026-06", "--waterfall-zero"])
    got = capsys.readouterr()
    assert got.out.startswith(default.out)
    assert "Operating profit waterfall (2026-06, by department):" in got.out
    assert p.exists() and "Axis includes zero" in p.read_text(encoding="utf-8")
    assert f"Saved waterfall chart to {p}" in got.err


@pytest.mark.parametrize("args", [
    ["--waterfall", "--waterfall-top", "-1"],
    ["--waterfall", "--waterfall-month", "2026-12"],
    ["--waterfall", "--waterfall-by", "month"],
])
def test_cli_rejects_bad_waterfall_options(args, capsys):
    with pytest.raises(SystemExit) as exc:
        main([str(SAMPLES[1])] + args)
    assert exc.value.code == 2
    assert capsys.readouterr().out == ""


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_web_demo_waterfall_matches_python(tmp_path):
    cases = []
    texts = [p.read_text(encoding="utf-8") for p in SAMPLES]
    texts += [
        csv('2026-01,"R&D","<Lab> ""A"" \'quoted\'",revenue,-500.25,120.75\n'
            '2026-02,"R&D","<Lab> ""A"" \'quoted\'",expense,30.10,90.20\n'
            '2026-02,B,Very Long Account Name That Needs Several Lines,revenue,5,8\n'
            '2026-03,B,Future,revenue,100,\n'),
        csv("2026-01,A,Cost,expense,500,800\n2026-01,B,Cost,expense,100,200\n"),
        csv("2026-01,A,Zero,revenue,0,0\n"),
        csv("2026-01,__proto__,Constructor,revenue,100.10,100.30\n"
            "2026-01,Zed,constructor,revenue,50,20\n"),
    ]
    for i, text in enumerate(texts):
        for by in ("line", "department", "account"):
            for top in (4, 6, None):
                for zoom in (True, False):
                    cases.append({"csv": text, "by": by, "top": top, "month": None,
                                  "zoom": zoom, "theme": "dark" if i % 2 else "light"})
        cases.append({"csv": text, "by": "line", "top": 6, "month": "2026-01", "zoom": True, "theme": "light"})
    data = tmp_path / "cases.json"
    data.write_text(json.dumps(cases), encoding="utf-8")
    out = subprocess.run(["node", str(ROOT / "tests" / "waterfall_parity.js"), str(data)],
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    js = json.loads(out)
    assert len(js) == len(cases)
    for c, result in zip(cases, js):
        w = build_waterfall(compute_variances(load_csv(c["csv"])), by=c["by"], top=c["top"], month=c["month"])
        jw = result["waterfall"]
        for key in ("by", "period"):
            assert jw[key] == w[key]
        for key in ("profit_budget", "profit_actual", "profit_variance", "favorable_total", "unfavorable_total"):
            assert jw[key] == pytest.approx(w[key], abs=1e-6)
        assert len(jw["steps"]) == len(w["steps"])
        for a, b in zip(jw["steps"], w["steps"]):
            for key in ("label", "detail", "kind", "count"):
                assert a[key] == b[key]
            for key in ("value", "start", "end"):
                assert a[key] == pytest.approx(b[key], abs=1e-6)
        assert result["text"] == format_waterfall(w)
        assert result["svg"] == waterfall_svg(w, zoom=c["zoom"], theme=c["theme"])


def test_demo_loads_waterfall_before_app():
    html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert html.index('src="waterfall.js"') < html.index('src="app.js"')
    assert "renderWaterfall(lines)" in (ROOT / "docs" / "app.js").read_text(encoding="utf-8")
