"""Excel (.xlsx) export of the variance report, for the monthly business review.

One workbook with the numbers people actually paste into the MBR deck:

* **Summary**: months covered, thresholds, revenue / expenses / operating profit (budget, actual,
  variance, %), material and run-rate counts, and the full-year outlook when there is one
* **Commentary**: the narrative, one paragraph or bullet per row
* **Variances**: every closed line with real numbers (not text), $ and % formats, frozen header
  and a filter, plus the F/U, material and run-rate / timing columns
* **Price-volume-mix** and **Full-year outlook**: only when the data has units / open months

Written with the standard library only (zipfile + XML strings), so the package keeps zero
dependencies. ``docs/xlsx.js`` builds the same workbook in the browser for the web demo's
*Download Excel* button; ``tests/test_excel.py`` checks both produce identical sheets.
Text goes in as inline strings, never formulas, so a cell like ``=HYPERLINK(...)`` stays text.
"""
from __future__ import annotations

import io
import math
import re
import zipfile
from pathlib import Path
from typing import Iterable
from xml.sax.saxutils import escape

from .commentary import generate_commentary
from .core import VarianceLine
from .forecast import Outlook
from .pvm import decompose_pvm
from .runrate import DEFAULT_MIN_MONTHS, RUN_RATE, TIMING, detect_run_rate, run_lengths

MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# style name -> cellXfs index in STYLES_XML (docs/xlsx.js uses the same table)
STYLE = {"title": 1, "header": 2, "money": 3, "pct": 4, "wrap": 5, "bold": 6, "moneyBold": 7, "price": 8,
         "pctBold": 9, "units": 10}


# ---------------------------------------------------------------- workbook layout (mirrored in xlsx.js)

def _c(v, s=None):
    if v is None:
        return {"s": s} if s else None
    return {"v": v, "s": s} if s else {"v": v}


def _fu(good: bool) -> str:
    return "F" if good else "U"


def _pct(var: float, base: float):
    return None if base == 0 else var / abs(base)


def _bar(label, budget, actual, good, bold=False):
    m, p = ("moneyBold", "pctBold") if bold else ("money", "pct")
    return [_c(label, "bold" if bold else None), _c(budget, m), _c(actual, m), _c(actual - budget, m),
            _c(_pct(actual - budget, budget), p), _c(_fu(good))]


def build_sheets(lines: list[dict], pvm: list[dict], outlook: dict | None, commentary: str, meta: dict) -> list[dict]:
    """Workbook layout from plain dicts. ``lines`` carry ``pattern`` and ``run``; ``meta`` has
    ``run_rate_months``, ``run_rate_items`` and optional ``pct_threshold`` / ``abs_threshold``."""
    months = sorted({l["month"] for l in lines})
    tot = lambda t, k: sum(l[k] for l in lines if l["account_type"] == t)  # noqa: E731
    rb, ra, eb, ea = tot("revenue", "budget"), tot("revenue", "actual"), tot("expense", "budget"), tot("expense", "actual")
    pb, pa = rb - eb, ra - ea

    summary = [[_c("Budget vs actuals variance report", "title")],
               [_c("Months"), _c(months[0] if len(months) == 1 else f"{months[0]} to {months[-1]}")]]
    if meta.get("pct_threshold") is not None:
        summary.append([_c("Materiality %"), _c(meta["pct_threshold"], "pct")])
    if meta.get("abs_threshold") is not None:
        summary.append([_c("Materiality $"), _c(meta["abs_threshold"], "money")])
    summary += [[_c("Run-rate months"), _c(meta["run_rate_months"])], [],
                [_c(h, "header") for h in ("", "Budget", "Actual", "Variance", "Var %", "F/U")],
                _bar("Revenue", rb, ra, ra >= rb), _bar("Expenses", eb, ea, ea <= eb),
                _bar("Operating profit", pb, pa, pa >= pb, bold=True), [],
                [_c("Lines analyzed"), _c(len(lines))],
                [_c("Material variances"), _c(sum(1 for l in lines if l["material"]))],
                [_c("Run-rate items"), _c(meta["run_rate_items"])]]
    if outlook:
        o = outlook
        summary += [[], [_c(h, "header") for h in ("Full year", "Budget", "Outlook", "Variance", "Var %", "F/U")],
                    _bar("Revenue", o["revenue_budget"], o["revenue_outlook"], o["revenue_outlook"] >= o["revenue_budget"]),
                    _bar("Expenses", o["expense_budget"], o["expense_outlook"], o["expense_outlook"] <= o["expense_budget"]),
                    _bar("Operating profit", o["profit_budget"], o["profit_outlook"], o["profit_variance"] >= 0, bold=True),
                    [_c("Actuals through"), _c(o["through"])],
                    [_c("Forecast method"), _c(f"{o['method']}, last {o['trailing_months']} months")]]
    summary += [[], [_c("The Commentary sheet has the write-up; Variances has every line.")]]
    sheets = [{"name": "Summary", "widths": [30, 14, 14, 14, 10, 8], "freeze": 0, "rows": summary}]

    text = [[_c("Variance commentary", "title")], []]
    text += [[_c(t, "wrap")] if t.strip() else [] for t in commentary.split("\n")]
    sheets.append({"name": "Commentary", "widths": [120], "freeze": 0, "rows": text})

    hdr = ("Month", "Department", "Account", "Type", "Budget", "Actual", "Variance", "Var %", "F/U", "Material",
           "Pattern", "Months running")
    var = [[_c(h, "header") for h in hdr]]
    for l in lines:
        var.append([_c(l["month"]), _c(l["department"]), _c(l["account"]), _c(l["account_type"]),
                    _c(l["budget"], "money"), _c(l["actual"], "money"), _c(l["variance"], "money"),
                    _c(l["variance_pct"], "pct"), _c(_fu(l["favorable"])), _c("yes" if l["material"] else None),
                    _c(l["pattern"] or None), _c(l["run"] if l["material"] and l["run"] else None)])
    sheets.append({"name": "Variances", "widths": [10, 16, 26, 10, 13, 13, 13, 9, 6, 10, 10, 15], "freeze": 1,
                   "filter": True, "rows": var})

    if pvm:
        rows = [[_c(f"Revenue price / volume / mix ({pvm[0]['period']})", "title")],
                [_c("Price + volume + mix = actual - budget, for every product and group.")],
                [_c(h, "header") for h in ("Group / product", "Budget units", "Actual units", "Budget price",
                                           "Actual price", "Budget", "Price", "Volume", "Mix", "Actual", "Variance")]]
        for g in pvm:
            rows.append([_c(g["department"], "bold"), _c(g["budget_units"], "units"), _c(g["actual_units"], "units"),
                         None, None] + [_c(g[k], "moneyBold") for k in
                                        ("budget", "price_effect", "volume_effect", "mix_effect", "actual", "variance")])
            for p in g["products"]:
                rows.append([_c("  " + p["account"]), _c(p["budget_units"], "units"), _c(p["actual_units"], "units"),
                             _c(p["budget_price"], "price"), _c(p["actual_price"], "price")] +
                            [_c(p[k], "money") for k in
                             ("budget", "price_effect", "volume_effect", "mix_effect", "actual", "variance")])
        sheets.append({"name": "Price-volume-mix", "widths": [26, 13, 13, 13, 13, 13, 13, 13, 13, 13, 13],
                       "freeze": 3, "rows": rows})

    if outlook:
        o, om = outlook, outlook["open_months"]
        span = om[0] if len(om) == 1 else f"{om[0]} to {om[-1]}"
        rows = [[_c(f"Full-year outlook: {o['method']} method, actuals through {o['through']}", "title")],
                [_c(f"Open months {span}. Outlook = YTD actuals + forecast for the open months, "
                    f"based on the last {o['trailing_months']} closed months.")],
                [_c(h, "header") for h in ("Department", "Account", "Type", "YTD budget", "YTD actual",
                                           "Remaining budget", "Remaining forecast", "FY budget", "FY outlook",
                                           "Variance", "F/U", "Basis", "Trend ratio")]]
        for l in o["lines"]:
            rows.append([_c(l["department"]), _c(l["account"]), _c(l["account_type"])] +
                        [_c(l[k], "money") for k in ("ytd_budget", "ytd_actual", "remaining_budget",
                                                      "remaining_forecast", "fy_budget", "fy_outlook", "variance")] +
                        [_c(_fu(l["favorable"])), _c(l["basis"]), _c(l["ratio"], "pct")])
        rows.append([_c("Operating profit", "bold"), None, None, None, None, None, None,
                     _c(o["profit_budget"], "moneyBold"), _c(o["profit_outlook"], "moneyBold"),
                     _c(o["profit_variance"], "moneyBold"), _c(_fu(o["profit_variance"] >= 0))])
        rows += [[], [_c(h, "header") for h in ("Month", "Budget profit", "Actual profit", "Forecast profit")]]
        for m in o["months"]:
            rows.append([_c(m["month"]), _c(m["budget_profit"], "money"), _c(m["actual_profit"], "money"),
                         _c(m["forecast_profit"], "money")])
        sheets.append({"name": "Full-year outlook", "widths": [16, 24, 10, 13, 13, 16, 18, 13, 13, 13, 6, 10, 12],
                       "freeze": 3, "rows": rows})
    return sheets


def report_inputs(lines: Iterable[VarianceLine], run_rate_months: int = DEFAULT_MIN_MONTHS,
                  outlook: Outlook | None = None, commentary: str | None = None,
                  pct_threshold: float | None = None, abs_threshold: float | None = None) -> dict:
    """Plain-dict inputs for ``build_sheets`` (the same shape the web demo passes to xlsx.js)."""
    lines = list(lines)
    if not lines:
        raise ValueError("no closed months to export: fill in actuals for at least one month")
    runs = run_lengths(lines)
    rows = []
    for l in lines:
        run = runs.get((l.month, l.department, l.account), 0)
        pattern = "" if not l.material else RUN_RATE if run >= run_rate_months else TIMING
        rows.append({**l.to_dict(), "pattern": pattern, "run": run})
    rr = sum(1 for p in detect_run_rate(lines, run_rate_months) if p.pattern == RUN_RATE)
    if commentary is None:
        commentary = generate_commentary(lines, run_rate_months=run_rate_months, outlook=outlook)
    meta = {"run_rate_months": run_rate_months, "run_rate_items": rr,
            "pct_threshold": pct_threshold, "abs_threshold": abs_threshold}
    return {"lines": rows, "pvm": [g.to_dict() for g in decompose_pvm(lines)],
            "outlook": outlook.to_dict() if outlook else None, "commentary": commentary, "meta": meta}


def build_report(lines: Iterable[VarianceLine], **kw) -> list[dict]:
    """Sheets for the report on closed months (``compute_variances`` output). Keyword args:
    ``run_rate_months``, ``outlook``, ``commentary`` (default: generate_commentary), ``pct_threshold``,
    ``abs_threshold`` (shown on the Summary sheet when given)."""
    d = report_inputs(lines, **kw)
    return build_sheets(d["lines"], d["pvm"], d["outlook"], d["commentary"], d["meta"])


# ---------------------------------------------------------------- SpreadsheetML writer

_BAD_CHARS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _num(x: float) -> str:
    """Number as text, written the way JavaScript's String(x) does, so xlsx.js gives the same bytes."""
    x = float(x)
    if not math.isfinite(x):
        raise ValueError(f"cannot write {x} to a cell")
    if x == int(x) and abs(x) < 1e21:
        return str(int(x))
    r = repr(x)
    if "e" not in r:
        return r
    mant, e = r.split("e")
    e = int(e)
    if -6 <= e < 0:  # JS keeps fixed notation down to 1e-6
        sign = "-" if mant.startswith("-") else ""
        return f"{sign}0.{'0' * (-e - 1)}{mant.lstrip('-').replace('.', '')}"
    return f"{mant}e{'-' if e < 0 else '+'}{abs(e)}"


def _col(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _text(s: str) -> str:
    return escape(_BAD_CHARS.sub("", s))


def _cell(ref: str, c: dict | None) -> str:
    if not c:
        return ""
    s = f' s="{STYLE[c["s"]]}"' if c.get("s") else ""
    if "v" not in c:
        return f'<c r="{ref}"{s}/>' if s else ""
    v = c["v"]
    if isinstance(v, str):
        return f'<c r="{ref}"{s} t="inlineStr"><is><t xml:space="preserve">{_text(v)}</t></is></c>'
    return f'<c r="{ref}"{s}><v>{_num(v)}</v></c>'


def sheet_xml(sheet: dict) -> str:
    rows = sheet["rows"]
    ncol = max([len(r) for r in rows] + [1])
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">']
    f = sheet.get("freeze", 0)
    pane = (f'<pane ySplit="{f}" topLeftCell="A{f + 1}" activePane="bottomLeft" state="frozen"/>'
            '<selection pane="bottomLeft"/>') if f else ""
    out.append(f'<sheetViews><sheetView workbookViewId="0">{pane}</sheetView></sheetViews>')
    out.append("<cols>" + "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>'
                                  for i, w in enumerate(sheet["widths"])) + "</cols>")
    out.append("<sheetData>")
    for i, r in enumerate(rows):
        cells = "".join(_cell(f"{_col(j)}{i + 1}", c) for j, c in enumerate(r))
        out.append(f'<row r="{i + 1}">{cells}</row>' if cells else f'<row r="{i + 1}"/>')
    out.append("</sheetData>")
    if sheet.get("filter"):
        out.append(f'<autoFilter ref="A1:{_col(ncol - 1)}{len(rows)}"/>')
    out.append("</worksheet>")
    return "".join(out)


STYLES_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<numFmts count="3"><numFmt numFmtId="164" formatCode="&quot;$&quot;#,##0;[Red]-&quot;$&quot;#,##0"/>'
    '<numFmt numFmtId="165" formatCode="0.0%"/><numFmt numFmtId="166" formatCode="&quot;$&quot;#,##0.00"/></numFmts>'
    '<fonts count="3"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="14"/><name val="Calibri"/></font></fonts>'
    '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FFDDE5F5"/><bgColor indexed="64"/></patternFill></fill></fills>'
    '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
    '<border><left/><right/><top/><bottom style="thin"><color auto="1"/></bottom><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="11"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
    '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1"/>'
    '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
    '<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
    '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
    '<xf numFmtId="164" fontId="1" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1"/>'
    '<xf numFmtId="166" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
    '<xf numFmtId="165" fontId="1" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1"/>'
    '<xf numFmtId="3" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')


def xlsx_parts(sheets: list[dict]) -> list[tuple[str, str]]:
    """(path, xml) for every file in the .xlsx zip, in order."""
    n = len(sheets)
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" '
          'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/styles.xml" '
          'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>' +
          "".join(f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" '
                  'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                  for i in range(n)) + "</Types>")
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
            'officeDocument" Target="xl/workbook.xml"/></Relationships>')
    names = "".join(f'<sheet name="{_text(s["name"]).replace(chr(34), "&quot;")}" sheetId="{i + 1}" r:id="rId{i + 1}"/>'
                    for i, s in enumerate(sheets))
    defined = "".join(
        f'<definedName name="_xlnm._FilterDatabase" localSheetId="{i}" hidden="1">'
        f"&apos;{_text(s['name'])}&apos;!$A$1:${_col(max(len(r) for r in s['rows']) - 1)}${len(s['rows'])}</definedName>"
        for i, s in enumerate(sheets) if s.get("filter"))
    wb = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
          '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
          f"<sheets>{names}</sheets>" + (f"<definedNames>{defined}</definedNames>" if defined else "") + "</workbook>")
    wb_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
               '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
               "".join(f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                       f'relationships/worksheet" Target="worksheets/sheet{i + 1}.xml"/>' for i in range(n)) +
               f'<Relationship Id="rId{n + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
               'relationships/styles" Target="styles.xml"/></Relationships>')
    return ([("[Content_Types].xml", ct), ("_rels/.rels", rels), ("xl/workbook.xml", wb),
             ("xl/_rels/workbook.xml.rels", wb_rels), ("xl/styles.xml", STYLES_XML)] +
            [(f"xl/worksheets/sheet{i + 1}.xml", sheet_xml(s)) for i, s in enumerate(sheets)])


def xlsx_bytes(sheets: list[dict]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, xml in xlsx_parts(sheets):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))  # fixed date: same input, same file
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, xml.encode("utf-8"))
    return buf.getvalue()


def export_excel(lines: Iterable[VarianceLine], path: str | Path, **kw) -> Path:
    """Write the variance report to ``path`` (.xlsx). Keyword args go to ``build_report``."""
    path = Path(path)
    path.write_bytes(xlsx_bytes(build_report(lines, **kw)))
    return path
