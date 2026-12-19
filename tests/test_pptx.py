import json
import re
import shutil
import subprocess
import zipfile
from io import BytesIO
from pathlib import Path

import pytest

from variance_analyst import compute_variances, decompose_pvm, forecast_full_year, load_csv, summarize
from variance_analyst.cli import main
from variance_analyst.excel import report_inputs
from variance_analyst.pptx import (build_pptx_bytes, build_pptx_report, export_pptx, fmt_money,
                                   fmt_pct, fmt_signed, pptx_parts)

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "data" / "sample_budget_vs_actuals.csv"
FY = ROOT / "data" / "sample_full_year.csv"
PVM = ROOT / "data" / "sample_revenue_pvm.csv"
HDR = "month,department,account,account_type,budget,actual\n"
NODE = shutil.which("node") is None


def inputs(path):
    rows = load_csv(path)
    outlook = forecast_full_year(rows) if any(r["actual"] is None for r in rows) else None
    return compute_variances(rows), outlook


def parts(data):
    with zipfile.ZipFile(BytesIO(data)) as z:
        return {n: z.read(n).decode() for n in z.namelist()}


def slide_texts(xml):
    return re.findall(r"<a:t[^>]*>(.*?)</a:t>", xml)


def open_deck(data):
    pptx = pytest.importorskip("pptx")
    return pptx.Presentation(BytesIO(data))


def table_named(slide, name):
    return next(sh.table for sh in slide.shapes if sh.has_table and sh.name == name)


def all_text(slide):
    bits = []
    for sh in slide.shapes:
        if sh.has_table:
            for row in sh.table.rows:
                bits.extend(c.text for c in row.cells)
        elif sh.has_text_frame:
            bits.append(sh.text)
    return "\n".join(bits)


def test_main_sample_is_two_widescreen_slides():
    ls, _ = inputs(MAIN)
    prs = open_deck(build_pptx_bytes(ls, pct_threshold=0.1, abs_threshold=5000))
    assert len(prs.slides) == 2
    assert prs.slide_width == 12192000 and prs.slide_height == 6858000
    assert "Executive Summary & Profit Bridge" in all_text(prs.slides[0])
    assert "Top Material Variances" in all_text(prs.slides[1])
    assert "ppt/slides/slide3.xml" not in parts(build_pptx_bytes(ls))


def test_kpi_table_ties_to_summarize():
    ls, _ = inputs(MAIN)
    s = summarize(ls)
    prs = open_deck(build_pptx_bytes(ls, pct_threshold=0.1, abs_threshold=5000))
    kpi = table_named(prs.slides[0], "KPI")
    assert [kpi.cell(0, j).text for j in range(6)] == ["", "Budget", "Actual", "Variance $", "Variance %", "F/U"]
    assert kpi.cell(1, 0).text == "Revenue"
    assert kpi.cell(3, 0).text == "Operating profit"
    assert kpi.cell(3, 1).text == fmt_money(s["profit_budget"])
    assert kpi.cell(3, 2).text == fmt_money(s["profit_actual"])
    assert kpi.cell(3, 3).text == fmt_signed(s["profit_variance"])
    assert kpi.cell(3, 5).text == ("F" if s["profit_variance"] >= 0 else "U")
    text = all_text(prs.slides[0])
    assert "Period covered: 2026-01 to 2026-06" in text
    assert "Materiality:" in text and "$5,000" in text
    assert "Budget operating profit + revenue variance" in text
    assert "11 of 90 lines are material" in text
    assert "2 run-rate items" in text


def test_top_variances_are_capped_and_classified():
    ls, _ = inputs(MAIN)
    prs = open_deck(build_pptx_bytes(ls))
    table = table_named(prs.slides[1], "Variances")
    assert len(table.rows) == 11  # header + top 10 of 11
    assert table.cell(1, 0).text == "2026-05"
    assert "Subscription Revenue" in table.cell(1, 1).text
    assert table.cell(1, 6).text == "U"
    assert table.cell(1, 7).text == "run-rate ×2"
    patterns = {table.cell(i, 7).text for i in range(1, len(table.rows))}
    assert "timing" in patterns and any(p.startswith("run-rate") for p in patterns)
    assert "Showing the top 10 of 11 material variances." in all_text(prs.slides[1])
    assert "11 material variances" in all_text(prs.slides[1])


def test_pvm_sample_adds_bridge_slide():
    ls, _ = inputs(PVM)
    data = build_pptx_bytes(ls, pct_threshold=0.1, abs_threshold=5000)
    prs = open_deck(data)
    assert len(prs.slides) == 3
    text = all_text(prs.slides[2])
    assert "Price / Volume / Mix Bridge" in text
    assert "Price + volume + mix = total revenue variance" in text
    table = table_named(prs.slides[2], "PVM")
    groups = {g.department: g for g in decompose_pvm(ls)}
    row = next(i for i in range(len(table.rows)) if table.cell(i, 0).text == "Subscriptions")
    g = groups["Subscriptions"]
    assert table.cell(row, 2).text == fmt_signed(g.price_effect)
    assert table.cell(row, 3).text == fmt_signed(g.volume_effect)
    assert table.cell(row, 4).text == fmt_signed(g.mix_effect)
    assert table.cell(row, 6).text == fmt_signed(g.variance)
    assert "Starter Plan" in all_text(prs.slides[2])
    price = sum(g.price_effect for g in groups.values())
    assert fmt_signed(price) in all_text(prs.slides[2])


def test_full_year_sample_adds_outlook_and_monthly_path():
    ls, o = inputs(FY)
    data = build_pptx_bytes(ls, outlook=o, pct_threshold=0.1, abs_threshold=5000)
    names = parts(data)
    assert [f"ppt/slides/slide{i}.xml" for i in range(1, 5)] == [n for n in
        (f"ppt/slides/slide{i}.xml" for i in range(1, 5)) if n in names]
    prs = open_deck(data)
    assert len(prs.slides) == 4
    outlook = all_text(prs.slides[2])
    assert "Full-Year Outlook" in outlook
    assert "trend method" in outlook and "trailing 3 months" in outlook
    assert "actuals through 2026-06" in outlook
    kpi = table_named(prs.slides[2], "OutlookKPI")
    assert kpi.cell(3, 0).text == "Operating profit"
    assert kpi.cell(3, 1).text == fmt_money(o.profit_budget)
    assert kpi.cell(3, 2).text == fmt_money(o.profit_outlook)
    assert kpi.cell(3, 3).text == fmt_signed(o.profit_variance)
    drivers = table_named(prs.slides[2], "Drivers")
    assert "Subscription Revenue" in drivers.cell(1, 0).text
    assert "trend" in drivers.cell(1, 5).text
    path = table_named(prs.slides[3], "Path")
    assert len(path.rows) == 13
    assert path.cell(1, 4).text == "Actual" and path.cell(7, 4).text == "Forecast"
    assert path.cell(7, 2).text == "—"


def test_no_material_variances_says_so():
    ls = compute_variances(load_csv(HDR + "2026-01,Sales,Widgets,revenue,100,100\n"), 0.5, 1000)
    prs = open_deck(build_pptx_bytes(ls, pct_threshold=0.5, abs_threshold=1000))
    assert "No material variances at the current thresholds." in all_text(prs.slides[1])
    assert not any(sh.has_table and sh.name == "Variances" for sh in prs.slides[1].shapes)


def test_zero_budget_percent_is_na():
    ls = compute_variances(load_csv(HDR + "2026-01,Sales,New,revenue,0,8000\n"), 0.1, 1000)
    prs = open_deck(build_pptx_bytes(ls, pct_threshold=0.1, abs_threshold=1000))
    table = table_named(prs.slides[1], "Variances")
    assert table.cell(1, 5).text == "n/a"
    assert fmt_pct(None) == "n/a"


def test_special_characters_are_escaped_and_readable():
    ls = compute_variances(load_csv(
        HDR + '2026-01,R&D <Lab>,=HYPERLINK("x"),expense,10000,1000\n'), 0.1, 100)
    data = build_pptx_bytes(ls, pct_threshold=0.1, abs_threshold=100)
    xml = parts(data)["ppt/slides/slide2.xml"]
    assert "R&amp;D &lt;Lab&gt;" in xml
    assert "&lt;Lab&gt;" in xml and "<Lab>" not in xml
    prs = open_deck(data)
    table = table_named(prs.slides[1], "Variances")
    assert "R&D <Lab>" in table.cell(1, 1).text
    assert '=HYPERLINK("x")' in table.cell(1, 1).text


def test_control_characters_are_dropped():
    ls = compute_variances(load_csv(HDR + "2026-01,Sales,Cloud\x07 Hosting,expense,20000,1000\n"), 0.1, 100)
    xml = parts(build_pptx_bytes(ls))["ppt/slides/slide2.xml"]
    assert "Cloud Hosting" in xml and "\x07" not in xml


def test_output_is_deterministic():
    ls, o = inputs(FY)
    assert build_pptx_bytes(ls, outlook=o) == build_pptx_bytes(ls, outlook=o)


def test_no_closed_months_is_rejected():
    with pytest.raises(ValueError, match="no closed months"):
        build_pptx_bytes([])


def test_export_pptx_writes_a_file(tmp_path):
    ls, o = inputs(FY)
    path = export_pptx(ls, tmp_path / "mbr.pptx", outlook=o, pct_threshold=0.1, abs_threshold=5000)
    assert path.exists() and path.read_bytes()[:2] == b"PK"
    assert len(open_deck(path.read_bytes()).slides) == 4


def test_cli_writes_pptx_and_still_prints_commentary(tmp_path, capsys):
    out = tmp_path / "mbr.pptx"
    main([str(FY), "--pptx", str(out)])
    cap = capsys.readouterr()
    assert "Operating profit" in cap.out and "Full-year outlook" in cap.out
    assert f"Saved PowerPoint deck to {out}" in cap.err
    names = parts(out.read_bytes())
    assert "ppt/slides/slide4.xml" in names


def test_slide_model_titles_follow_the_data():
    ls, _ = inputs(MAIN)
    assert [s["title"] for s in build_pptx_report(ls)] == [
        "Executive Summary & Profit Bridge", "Top Material Variances"]
    ls, _ = inputs(PVM)
    assert build_pptx_report(ls)[2]["title"] == "Price / Volume / Mix Bridge"
    ls, o = inputs(FY)
    assert [s["title"] for s in build_pptx_report(ls, outlook=o)][2:] == [
        "Full-Year Outlook", "Monthly Operating Profit"]


@pytest.mark.skipif(NODE, reason="node not installed")
@pytest.mark.parametrize("sample", [MAIN, FY, PVM], ids=["main", "full-year", "pvm"])
def test_web_demo_pptx_matches_python(tmp_path, sample):
    ls, o = inputs(sample)
    d = report_inputs(ls, outlook=o, pct_threshold=0.1, abs_threshold=5000)
    src, dst = tmp_path / "in.json", tmp_path / "js.pptx"
    src.write_text(json.dumps(d))
    js_slides = json.loads(subprocess.run(["node", str(ROOT / "tests" / "pptx_parity.js"), str(src), str(dst)],
                                          capture_output=True, text=True, check=True).stdout)
    py_slides = build_pptx_report(ls, outlook=o, pct_threshold=0.1, abs_threshold=5000, commentary=d["commentary"])
    assert js_slides == json.loads(json.dumps(py_slides))
    js_parts = parts(dst.read_bytes())
    assert js_parts == dict(pptx_parts(py_slides))
