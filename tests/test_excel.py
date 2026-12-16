import json
import re
import shutil
import subprocess
import zipfile
from io import BytesIO
from pathlib import Path

import pytest

from variance_analyst import compute_variances, forecast_full_year, load_csv, summarize
from variance_analyst.cli import main
from variance_analyst.excel import (_col, _num, build_report, export_excel, report_inputs, xlsx_bytes,
                                    xlsx_parts)

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "data" / "sample_budget_vs_actuals.csv"
FY = ROOT / "data" / "sample_full_year.csv"
PVM = ROOT / "data" / "sample_revenue_pvm.csv"
HDR = "month,department,account,account_type,budget,actual\n"
NODE = shutil.which("node") is None


def inputs(path, **kw):
    rows = load_csv(path)
    outlook = forecast_full_year(rows) if any(r["actual"] is None for r in rows) else None
    return compute_variances(rows), outlook


def sheet_cells(xml):
    """{ref: (type, style, value)} from a worksheet XML string."""
    out = {}
    for m in re.finditer(r'<c r="([A-Z]+\d+)"( s="(\d+)")?( t="inlineStr")?(/>|>(.*?)</c>)', xml):
        ref, style, inline, body = m.group(1), m.group(3), m.group(4), m.group(6) or ""
        if inline:
            out[ref] = ("s", style, re.search(r"<t[^>]*>(.*)</t>", body).group(1))
        elif body:
            out[ref] = ("n", style, float(re.search(r"<v>(.*)</v>", body).group(1)))
    return out


def parts(data):
    with zipfile.ZipFile(BytesIO(data)) as z:
        return {n: z.read(n).decode() for n in z.namelist()}


def test_main_sample_workbook_has_three_sheets_and_every_line():
    ls, _ = inputs(MAIN)
    p = parts(xlsx_bytes(build_report(ls)))
    assert re.findall(r'<sheet name="([^"]+)"', p["xl/workbook.xml"]) == ["Summary", "Commentary", "Variances"]
    var = sheet_cells(p["xl/worksheets/sheet3.xml"])
    assert var["A1"][2] == "Month" and var["L1"][2] == "Months running"
    assert sum(1 for r in var if r.startswith("A")) == len(ls) + 1
    assert '<autoFilter ref="A1:L91"/>' in p["xl/worksheets/sheet3.xml"]
    assert 'ySplit="1"' in p["xl/worksheets/sheet3.xml"]


def test_numbers_are_numeric_cells_with_money_and_pct_formats():
    ls, _ = inputs(MAIN)
    var = sheet_cells(xlsx_parts(build_report(ls))[7][1])
    first = ls[0]
    assert var["E2"] == ("n", "3", first.budget)
    assert var["G2"][2] == pytest.approx(first.variance)
    assert var["H2"][:2] == ("n", "4") and var["H2"][2] == pytest.approx(first.variance_pct)


def test_summary_ties_to_summarize():
    ls, _ = inputs(MAIN)
    s = summarize(ls)
    cells = sheet_cells(xlsx_parts(build_report(ls, pct_threshold=0.1, abs_threshold=5000))[5][1])
    row = next(r[1:] for r, c in cells.items() if c[2] == "Operating profit")
    assert cells[f"B{row}"][2] == pytest.approx(s["profit_budget"])
    assert cells[f"D{row}"][2] == pytest.approx(s["profit_variance"])
    assert cells[f"F{row}"][2] == ("F" if s["profit_variance"] >= 0 else "U")
    labels = {c[2]: r for r, c in cells.items() if r.startswith("A")}
    assert cells["B" + labels["Material variances"][1:]][2] == s["material_count"]
    assert cells["B" + labels["Materiality %"][1:]] == ("n", "4", 0.1)
    assert cells["B" + labels["Run-rate items"][1:]][2] == 2  # cloud hosting + subscription revenue


def test_run_rate_and_timing_patterns_on_variances_sheet():
    ls, _ = inputs(MAIN)
    sheet = build_report(ls)[2]
    pats = {(r[0]["v"], r[2]["v"]): (r[10] or {}).get("v") for r in sheet["rows"][1:]}
    assert pats[("2026-06", "Cloud Hosting")] == "run-rate"
    assert pats[("2026-02", "Contractors")] == "timing"


def test_full_year_sample_adds_outlook_sheet_that_ties_out():
    ls, o = inputs(FY)
    sheets = build_report(ls, outlook=o)
    assert [s["name"] for s in sheets] == ["Summary", "Commentary", "Variances", "Full-year outlook"]
    rows = sheets[3]["rows"]
    total = next(r for r in rows if r and r[0] and r[0].get("v") == "Operating profit")
    assert total[8]["v"] == pytest.approx(o.profit_outlook) and total[9]["v"] == pytest.approx(o.profit_variance)
    assert sum(1 for r in rows if r and r[0] and re.fullmatch(r"\d{4}-\d{2}", str(r[0].get("v")))) == 12


def test_pvm_sample_adds_bridge_sheet_and_effects_add_up():
    ls, _ = inputs(PVM)
    sheets = build_report(ls)
    assert sheets[3]["name"] == "Price-volume-mix"
    for r in sheets[3]["rows"][3:]:
        budget, price, vol, mix, actual = (r[k]["v"] for k in range(5, 10))
        assert budget + price + vol + mix == pytest.approx(actual, abs=1e-6)


def test_commentary_sheet_one_row_per_line_and_custom_text():
    ls, _ = inputs(MAIN)
    rows = build_report(ls, commentary="Line one\n\n- bullet two")[1]["rows"]
    assert [r[0]["v"] if r else None for r in rows] == ["Variance commentary", None, "Line one", None, "- bullet two"]
    default = build_report(ls)[1]["rows"]
    assert default[2][0]["v"].startswith("Operating profit was")


def test_text_is_escaped_and_never_a_formula():
    ls = compute_variances(load_csv(HDR + '2026-01,R&D <Lab>,=HYPERLINK("x"),expense,100,90\n'))
    p = parts(xlsx_bytes(build_report(ls)))
    xml = p["xl/worksheets/sheet3.xml"]
    assert "R&amp;D &lt;Lab&gt;" in xml and "<f>" not in xml
    assert sheet_cells(xml)["C2"] == ("s", None, '=HYPERLINK("x")')


def test_control_characters_are_dropped():
    ls, _ = inputs(MAIN)
    xml = xlsx_parts(build_report(ls, commentary="bell\x07 here"))[6][1]
    assert "bell here" in xml and "\x07" not in xml


def test_output_is_deterministic():
    ls, o = inputs(FY)
    assert xlsx_bytes(build_report(ls, outlook=o)) == xlsx_bytes(build_report(ls, outlook=o))


def test_no_closed_months_is_rejected():
    with pytest.raises(ValueError, match="no closed months"):
        build_report([])


@pytest.mark.parametrize("i,ref", [(0, "A"), (25, "Z"), (26, "AA"), (701, "ZZ"), (702, "AAA")])
def test_column_letters(i, ref):
    assert _col(i) == ref


NUMS = [5000.0, -0.0, 0.1, 0.30000000000000004, -183519.73000000045, 1.2e-05, 1.5e-07, -3.25e-10, 1e21, 123456789.5]


def test_numbers_written_like_javascript():
    assert [_num(x) for x in NUMS[:8]] == ["5000", "0", "0.1", "0.30000000000000004", "-183519.73000000045",
                                          "0.000012", "1.5e-7", "-3.25e-10"]
    with pytest.raises(ValueError):
        _num(float("nan"))


@pytest.mark.skipif(NODE, reason="node not installed")
def test_numbers_match_node_string():
    js = subprocess.run(["node", "-e", f"console.log(JSON.stringify({json.dumps(NUMS)}.map(String)))"],
                        capture_output=True, text=True, check=True).stdout
    assert [_num(x) for x in NUMS] == json.loads(js)


def test_export_excel_and_openpyxl_reads_it(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    ls, o = inputs(FY)
    path = export_excel(ls, tmp_path / "report.xlsx", outlook=o, pct_threshold=0.1, abs_threshold=5000)
    wb = openpyxl.load_workbook(path)
    assert wb.sheetnames == ["Summary", "Commentary", "Variances", "Full-year outlook"]
    ws = wb["Variances"]
    assert ws.freeze_panes == "A2" and ws.auto_filter.ref == "A1:L91"
    assert ws["E2"].value == ls[0].budget and ws["E2"].number_format.startswith('"$"#,##0')
    assert ws["H2"].number_format == "0.0%"
    assert wb["Summary"]["A1"].font.b


def test_cli_writes_xlsx_and_still_prints_commentary(tmp_path, capsys):
    out = tmp_path / "mbr.xlsx"
    main([str(FY), "--xlsx", str(out)])
    cap = capsys.readouterr()
    assert "Operating profit" in cap.out and "Full-year outlook" in cap.out
    assert str(out) in cap.err
    names = re.findall(r'<sheet name="([^"]+)"', parts(out.read_bytes())["xl/workbook.xml"])
    assert names[-1] == "Full-year outlook"


@pytest.mark.skipif(NODE, reason="node not installed")
@pytest.mark.parametrize("sample", [MAIN, FY, PVM], ids=["main", "full-year", "pvm"])
def test_web_demo_xlsx_matches_python(tmp_path, sample):
    ls, o = inputs(sample)
    d = report_inputs(ls, outlook=o, pct_threshold=0.1, abs_threshold=5000)
    src, dst = tmp_path / "in.json", tmp_path / "js.xlsx"
    src.write_text(json.dumps(d))
    js_sheets = json.loads(subprocess.run(["node", str(ROOT / "tests" / "excel_parity.js"), str(src), str(dst)],
                                          capture_output=True, text=True, check=True).stdout)
    py_sheets = build_report(ls, outlook=o, pct_threshold=0.1, abs_threshold=5000, commentary=d["commentary"])
    assert js_sheets == json.loads(json.dumps(py_sheets))
    assert parts(dst.read_bytes()) == dict(xlsx_parts(py_sheets))
