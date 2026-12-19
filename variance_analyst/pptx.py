"""PowerPoint (.pptx) MBR deck of the variance report.

A 16:9 widescreen Monthly Business Review, built from the same report as the Excel export:

* **Slide 1 — Executive Summary & Profit Bridge**: period, thresholds, KPI table and the
  operating-profit bridge (budget profit → revenue variance → expense variance → actual profit)
* **Slide 2 — Top Material Variances**: the 10 largest material lines, with run-rate vs timing
* **Price / volume / mix**: only when the data has unit columns
* **Full-year outlook** and **monthly profit path**: only when the data has open months

Written with the standard library only (zipfile + XML strings), so the package keeps zero
dependencies. ``docs/pptx.js`` builds the same deck in the browser; ``tests/test_pptx.py``
checks both produce identical slide XML. Every string is XML-escaped and stored as text.
"""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from typing import Iterable
from xml.sax.saxutils import escape

from .core import VarianceLine
from .excel import report_inputs
from .forecast import Outlook
from .runrate import DEFAULT_MIN_MONTHS

MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"

# 16:9 widescreen, EMU (914400 EMU = 1 inch)
SW, SH = 12192000, 6858000
TOP_N = 10          # material variances on slide 2
PVM_ROWS = 12       # group + product rows on the PVM slide
DRIVER_N = 5        # outlook drivers

NAVY, INK, MUTED = "0E1C36", "1C2430", "5E6A7A"
LINE, PAPER, WHITE = "D8DEE8", "F4F7FB", "FFFFFF"
GOOD, BAD, GOOD_BG, BAD_BG = "0E7A45", "B42318", "E7F6EE", "FDECEC"
GOLD, BAND = "C4A35A", "E8EEF6"

_BAD_CHARS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f]")
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def _emu(inches: float) -> int:
    return int(round(inches * 914400))


# ---------------------------------------------------------------- formatting (mirrored in pptx.js)

def _round_away(x: float) -> int:
    """Round half away from zero, the same rule pptx.js uses (not banker's rounding)."""
    x = float(x)
    return int(x + 0.5) if x >= 0 else -int(-x + 0.5)


def _commas(n: int) -> str:
    s, sign = str(abs(n)), "-" if n < 0 else ""
    parts = []
    while s:
        parts.append(s[-3:])
        s = s[:-3]
    return sign + ",".join(reversed(parts))


def fmt_money(x: float) -> str:
    n = _round_away(x)
    return "$0" if n == 0 else ("-" if n < 0 else "") + "$" + _commas(abs(n))


def fmt_signed(x: float) -> str:
    n = _round_away(x)
    if n == 0:
        return "$0"
    return ("+" if n > 0 else "-") + "$" + _commas(abs(n))


def fmt_pct(p: float | None) -> str:
    """Signed percent to 1 decimal, or n/a when the base is zero."""
    if p is None:
        return "n/a"
    tenths = _round_away(float(p) * 1000)
    if tenths == 0:
        return "0.0%"
    sign = "+" if tenths > 0 else "-"
    a = abs(tenths)
    return f"{sign}{a // 10}.{a % 10}%"


def fmt_ratio(p: float | None) -> str:
    if p is None:
        return "n/a"
    tenths = _round_away(float(p) * 1000)
    a = abs(tenths)
    return f"{'-' if tenths < 0 else ''}{a // 10}.{a % 10}%"


def _pct_of(var: float, base: float):
    return None if base == 0 else var / abs(base)


def _fu(good: bool) -> str:
    return "F" if good else "U"


def _period(months: list[str]) -> str:
    return months[0] if len(months) == 1 else f"{months[0]} to {months[-1]}"


# ---------------------------------------------------------------- slide model (mirrored in pptx.js)

def _box(x, y, w, h, text="", *, fill=None, color=INK, sz=1400, bold=False, align="l",
         anchor="t", name="Text"):
    return {"t": "box", "x": x, "y": y, "w": w, "h": h, "text": text, "fill": fill,
            "color": color, "sz": sz, "b": bold, "align": align, "anchor": anchor, "name": name}


def _cell(text, *, fill=WHITE, color=INK, bold=False, align="l", sz=1100):
    return {"text": text, "fill": fill, "color": color, "b": bold, "align": align, "sz": sz}


def _table(x, y, w, h, cols, rows, name="Table"):
    return {"t": "table", "x": x, "y": y, "w": w, "h": h, "cols": cols, "rows": rows, "name": name}


def _header(title: str, period: str, page: int, pages: int) -> list[dict]:
    return [
        _box(0, 0, SW, _emu(0.92), fill=NAVY, name="Header"),
        _box(0, _emu(0.92), SW, _emu(0.06), fill=GOLD, name="Accent"),
        _box(_emu(0.45), _emu(0.10), _emu(8.2), _emu(0.28), "MONTHLY BUSINESS REVIEW",
             color=GOLD, sz=1100, bold=True, anchor="ctr", name="Kicker"),
        _box(_emu(0.45), _emu(0.38), _emu(8.6), _emu(0.46), title,
             color=WHITE, sz=2400, bold=True, anchor="ctr", name="Title"),
        _box(_emu(8.6), _emu(0.28), _emu(4.25), _emu(0.42), period,
             color=WHITE, sz=1400, align="r", anchor="ctr", name="Period"),
        _box(_emu(0.45), _emu(7.12), _emu(9.5), _emu(0.28),
             "AI Variance Analyst  ·  budget vs actuals", color=MUTED, sz=1000, anchor="ctr", name="Footer"),
        _box(_emu(10.2), _emu(7.12), _emu(2.65), _emu(0.28), f"{page}  /  {pages}",
             color=MUTED, sz=1000, align="r", anchor="ctr", name="Page"),
    ]


def _kpi_row(label, budget, actual, good, bold=False):
    var = actual - budget
    fill = BAND if bold else WHITE
    tone = GOOD if good else BAD
    return [
        _cell(label, fill=fill, bold=bold, sz=1200),
        _cell(fmt_money(budget), fill=fill, bold=bold, align="r", sz=1200),
        _cell(fmt_money(actual), fill=fill, bold=bold, align="r", sz=1200),
        _cell(fmt_signed(var), fill=fill, color=tone, bold=True, align="r", sz=1200),
        _cell(fmt_pct(_pct_of(var, budget)), fill=fill, color=tone, bold=bold, align="r", sz=1200),
        _cell(_fu(good), fill=GOOD_BG if good else BAD_BG, color=tone, bold=True, align="ctr", sz=1200),
    ]


def _hdr_cells(labels, aligns=None):
    aligns = aligns or ["l"] + ["r"] * (len(labels) - 1)
    return [_cell(h, fill=NAVY, color=WHITE, bold=True, align=a, sz=1100) for h, a in zip(labels, aligns)]


def _slide_summary(lines, meta, period, page, pages) -> dict:
    months_note = period
    tot = lambda t, k: sum(l[k] for l in lines if l["account_type"] == t)  # noqa: E731
    rb, ra = tot("revenue", "budget"), tot("revenue", "actual")
    eb, ea = tot("expense", "budget"), tot("expense", "actual")
    pb, pa = rb - eb, ra - ea
    rev_var, exp_var = ra - rb, ea - eb
    mat = sum(1 for l in lines if l["material"])
    shapes = _header("Executive Summary & Profit Bridge", months_note, page, pages)

    bits = [f"Period covered: {period}"]
    if meta.get("pct_threshold") is not None and meta.get("abs_threshold") is not None:
        bits.append(f"Materiality: {fmt_ratio(meta['pct_threshold'])} and {fmt_money(meta['abs_threshold'])}")
    elif meta.get("pct_threshold") is not None:
        bits.append(f"Materiality: {fmt_ratio(meta['pct_threshold'])}")
    elif meta.get("abs_threshold") is not None:
        bits.append(f"Materiality: {fmt_money(meta['abs_threshold'])}")
    bits.append(f"Run-rate: {meta['run_rate_months']}+ months")
    shapes.append(_box(_emu(0.45), _emu(1.12), _emu(12.4), _emu(0.32), "   ·   ".join(bits),
                       color=MUTED, sz=1200, anchor="ctr", name="Meta"))

    cols = [_emu(2.5), _emu(1.9), _emu(1.9), _emu(2.0), _emu(1.7), _emu(1.15)]
    tw = sum(cols)
    rows = [_hdr_cells(["", "Budget", "Actual", "Variance $", "Variance %", "F/U"],
                       ["l", "r", "r", "r", "r", "ctr"]),
            _kpi_row("Revenue", rb, ra, ra >= rb),
            _kpi_row("Expenses", eb, ea, ea <= eb),
            _kpi_row("Operating profit", pb, pa, pa >= pb, bold=True)]
    shapes.append(_table(_emu(0.45), _emu(1.52), tw, _emu(1.72), cols, rows, "KPI"))

    shapes.append(_box(_emu(0.45), _emu(3.40), _emu(12.4), _emu(0.32),
                       "Operating profit bridge", color=NAVY, sz=1400, bold=True, name="BridgeLabel"))
    # Budget OP + revenue variance − expense variance = actual OP
    steps = [
        ("Budget operating profit", fmt_money(pb), "Starting point", NAVY, NAVY, PAPER),
        ("Revenue variance", fmt_signed(rev_var), "Favorable" if rev_var >= 0 else "Unfavorable",
         GOOD if rev_var >= 0 else BAD, GOOD if rev_var >= 0 else BAD, GOOD_BG if rev_var >= 0 else BAD_BG),
        ("Expense variance", fmt_signed(exp_var), "Favorable" if exp_var <= 0 else "Unfavorable",
         GOOD if exp_var <= 0 else BAD, GOOD if exp_var <= 0 else BAD, GOOD_BG if exp_var <= 0 else BAD_BG),
        ("Actual operating profit", fmt_money(pa), "Favorable" if pa >= pb else "Unfavorable",
         NAVY, WHITE, NAVY),
    ]
    gap, card_w, card_h = _emu(0.22), _emu(2.95), _emu(1.28)
    x0, y0 = _emu(0.45), _emu(3.78)
    for i, (label, value, note, accent, value_color, fill) in enumerate(steps):
        x = x0 + i * (card_w + gap)
        shapes.append(_box(x, y0, card_w, card_h, fill=fill, name=f"Bridge{i}"))
        shapes.append(_box(x, y0, _emu(0.08), card_h, fill=accent, name=f"BridgeBar{i}"))
        shapes.append(_box(x + _emu(0.18), y0 + _emu(0.10), card_w - _emu(0.28), _emu(0.32),
                           label, color=GOLD if fill == NAVY else MUTED, sz=1100, bold=True, name=f"BridgeL{i}"))
        shapes.append(_box(x + _emu(0.18), y0 + _emu(0.42), card_w - _emu(0.28), _emu(0.42),
                           value, color=WHITE if fill == NAVY else value_color, sz=2000, bold=True, name=f"BridgeV{i}"))
        shapes.append(_box(x + _emu(0.18), y0 + _emu(0.88), card_w - _emu(0.28), _emu(0.28),
                           note, color=BAND if fill == NAVY else MUTED, sz=1100, name=f"BridgeN{i}"))

    shapes.append(_box(_emu(0.45), _emu(5.18), _emu(12.4), _emu(0.28),
                       "Budget operating profit + revenue variance − expense variance = actual operating profit.",
                       color=MUTED, sz=1100, name="BridgeNote"))

    profit_word = "favorable" if pa >= pb else "unfavorable"
    rev_word = "favorable" if ra >= rb else "unfavorable"
    exp_word = "favorable" if ea <= eb else "unfavorable"
    takes = [
        f"Operating profit {fmt_money(pa)} vs budget {fmt_money(pb)}, a {profit_word} variance of {fmt_money(abs(pa - pb))}.",
        f"Revenue {fmt_money(ra)} ({fmt_signed(rev_var)} vs plan, {rev_word}); expenses {fmt_money(ea)} ({fmt_signed(exp_var)} vs plan, {exp_word}).",
        f"{mat} of {len(lines)} lines are material; {meta['run_rate_items']} run-rate item{'s' if meta['run_rate_items'] != 1 else ''} to re-forecast.",
    ]
    shapes.append(_box(_emu(0.45), _emu(5.52), _emu(12.4), _emu(0.30), "Headline takeaways",
                       color=NAVY, sz=1400, bold=True, name="TakeLabel"))
    for i, t in enumerate(takes):
        shapes.append(_box(_emu(0.45), _emu(5.86) + i * _emu(0.36), _emu(12.4), _emu(0.34),
                           "•  " + t, color=INK, sz=1300, name=f"Take{i}"))
    return {"title": "Executive Summary & Profit Bridge", "shapes": shapes}


def _pattern(line: dict) -> str:
    if line.get("pattern") == "run-rate":
        return f"run-rate ×{line['run']}"
    return line.get("pattern") or ""


def _slide_variances(lines, meta, period, page, pages) -> dict:
    shapes = _header("Top Material Variances", period, page, pages)
    material = [l for l in lines if l["material"]]
    material.sort(key=lambda l: (-abs(l["variance"]), l["month"], l["department"], l["account"]))
    shown = material[:TOP_N]
    rr = meta["run_rate_items"]
    shapes.append(_box(_emu(0.45), _emu(1.12), _emu(12.4), _emu(0.36),
                       f"{len(material)} material variance{'s' if len(material) != 1 else ''}   ·   "
                       f"{rr} run-rate item{'s' if rr != 1 else ''}   ·   "
                       f"ranked by absolute variance",
                       color=NAVY, sz=1400, bold=True, anchor="ctr", name="Callout"))
    if not shown:
        shapes.append(_box(_emu(0.45), _emu(2.4), _emu(12.4), _emu(0.6),
                           "No material variances at the current thresholds.",
                           color=INK, sz=1800, name="Empty"))
        return {"title": "Top Material Variances", "shapes": shapes}

    labels = ["Month", "Line item / department", "Budget", "Actual", "Variance $", "Variance %", "F/U", "Pattern"]
    aligns = ["l", "l", "r", "r", "r", "r", "ctr", "l"]
    cols = [_emu(1.15), _emu(3.55), _emu(1.45), _emu(1.45), _emu(1.55), _emu(1.25), _emu(0.6), _emu(1.45)]
    rows = [_hdr_cells(labels, aligns)]
    for i, l in enumerate(shown):
        fill = PAPER if i % 2 else WHITE
        tone = GOOD if l["favorable"] else BAD
        rows.append([
            _cell(l["month"], fill=fill, sz=1100),
            _cell(f"{l['department']}  ·  {l['account']}", fill=fill, sz=1100),
            _cell(fmt_money(l["budget"]), fill=fill, align="r", sz=1100),
            _cell(fmt_money(l["actual"]), fill=fill, align="r", sz=1100),
            _cell(fmt_signed(l["variance"]), fill=fill, color=tone, bold=True, align="r", sz=1100),
            _cell(fmt_pct(l["variance_pct"]), fill=fill, color=tone, align="r", sz=1100),
            _cell(_fu(l["favorable"]), fill=GOOD_BG if l["favorable"] else BAD_BG, color=tone,
                  bold=True, align="ctr", sz=1100),
            _cell(_pattern(l), fill=fill, sz=1100),
        ])
    rh = _emu(0.36)
    shapes.append(_table(_emu(0.45), _emu(1.58), sum(cols), rh * len(rows), cols, rows, "Variances"))
    note = (f"Showing the top {len(shown)} of {len(material)} material variances."
            if len(material) > len(shown) else
            f"All {len(material)} material variance{'s' if len(material) != 1 else ''} are shown.")
    shapes.append(_box(_emu(0.45), _emu(6.72), _emu(12.4), _emu(0.28), note,
                       color=MUTED, sz=1100, name="VarNote"))
    return {"title": "Top Material Variances", "shapes": shapes}


def _slide_pvm(pvm, period, page, pages) -> dict:
    shapes = _header("Price / Volume / Mix Bridge", pvm[0]["period"] or period, page, pages)
    price = sum(g["price_effect"] for g in pvm)
    volume = sum(g["volume_effect"] for g in pvm)
    mix = sum(g["mix_effect"] for g in pvm)
    total = sum(g["variance"] for g in pvm)
    shapes.append(_box(_emu(0.45), _emu(1.12), _emu(12.4), _emu(0.32),
                       "Price + volume + mix = total revenue variance, for every product and group.",
                       color=MUTED, sz=1200, name="PvmNote"))
    cards = [("Price", price), ("Volume", volume), ("Mix", mix), ("Total revenue variance", total)]
    gap, card_w = _emu(0.22), _emu(2.95)
    for i, (label, value) in enumerate(cards):
        x = _emu(0.45) + i * (card_w + gap)
        good = value >= 0
        fill = NAVY if i == 3 else (GOOD_BG if good else BAD_BG)
        shapes.append(_box(x, _emu(1.52), card_w, _emu(1.05), fill=fill, name=f"PvmCard{i}"))
        shapes.append(_box(x + _emu(0.16), _emu(1.58), card_w - _emu(0.28), _emu(0.30),
                           label, color=GOLD if i == 3 else MUTED, sz=1200, bold=True, name=f"PvmL{i}"))
        shapes.append(_box(x + _emu(0.16), _emu(1.90), card_w - _emu(0.28), _emu(0.48),
                           fmt_signed(value), color=WHITE if i == 3 else (GOOD if good else BAD),
                           sz=2000, bold=True, name=f"PvmV{i}"))

    labels = ["Group / product", "Budget", "Price", "Volume", "Mix", "Actual", "Variance"]
    aligns = ["l", "r", "r", "r", "r", "r", "r"]
    cols = [_emu(3.3), _emu(1.5), _emu(1.5), _emu(1.5), _emu(1.5), _emu(1.5), _emu(1.55)]
    rows = [_hdr_cells(labels, aligns)]
    body = []
    for g in pvm:
        body.append(("group", g))
        for p in g["products"]:
            body.append(("product", p))
    clipped = body[:PVM_ROWS]
    for kind, item in clipped:
        group = kind == "group"
        fill = BAND if group else WHITE
        name = item["department"] if group else "    " + item["account"]
        tone = GOOD if item["variance"] >= 0 else BAD
        rows.append([
            _cell(name, fill=fill, bold=group, sz=1100),
            _cell(fmt_money(item["budget"]), fill=fill, bold=group, align="r", sz=1100),
            _cell(fmt_signed(item["price_effect"]), fill=fill, bold=group, align="r", sz=1100),
            _cell(fmt_signed(item["volume_effect"]), fill=fill, bold=group, align="r", sz=1100),
            _cell(fmt_signed(item["mix_effect"]), fill=fill, bold=group, align="r", sz=1100),
            _cell(fmt_money(item["actual"]), fill=fill, bold=group, align="r", sz=1100),
            _cell(fmt_signed(item["variance"]), fill=fill, color=tone, bold=True, align="r", sz=1100),
        ])
    rh = _emu(0.32)
    shapes.append(_table(_emu(0.45), _emu(2.74), sum(cols), rh * len(rows), cols, rows, "PVM"))
    if len(body) > len(clipped):
        shapes.append(_box(_emu(0.45), _emu(6.72), _emu(12.4), _emu(0.28),
                           f"Showing {len(clipped)} of {len(body)} group and product rows.",
                           color=MUTED, sz=1100, name="PvmClip"))
    return {"title": "Price / Volume / Mix Bridge", "shapes": shapes}


def _slide_outlook(outlook, period, page, pages) -> dict:
    o = outlook
    shapes = _header("Full-Year Outlook", period, page, pages)
    om = o["open_months"]
    span = om[0] if len(om) == 1 else f"{om[0]} to {om[-1]}"
    shapes.append(_box(_emu(0.45), _emu(1.12), _emu(12.4), _emu(0.34),
                       f"{o['method']} method  ·  trailing {o['trailing_months']} months  ·  "
                       f"actuals through {o['through']}  ·  forecast {span}",
                       color=MUTED, sz=1300, anchor="ctr", name="Method"))
    cols = [_emu(2.5), _emu(1.9), _emu(1.9), _emu(2.0), _emu(1.7), _emu(1.15)]
    rows = [_hdr_cells(["Full year", "Budget", "Outlook", "Variance $", "Variance %", "F/U"],
                       ["l", "r", "r", "r", "r", "ctr"]),
            _outlook_row("Revenue", o["revenue_budget"], o["revenue_outlook"],
                         o["revenue_outlook"] >= o["revenue_budget"]),
            _outlook_row("Expenses", o["expense_budget"], o["expense_outlook"],
                         o["expense_outlook"] <= o["expense_budget"]),
            _outlook_row("Operating profit", o["profit_budget"], o["profit_outlook"],
                         o["profit_variance"] >= 0, bold=True)]
    shapes.append(_table(_emu(0.45), _emu(1.54), sum(cols), _emu(1.72), cols, rows, "OutlookKPI"))

    rest = o["profit_variance"] - o["ytd_profit_variance"]
    shapes.append(_box(_emu(0.45), _emu(3.38), _emu(12.4), _emu(0.56),
                       f"Operating profit outlook {fmt_money(o['profit_outlook'])} vs full-year budget "
                       f"{fmt_money(o['profit_budget'])} ({fmt_signed(o['profit_variance'])}): "
                       f"{fmt_signed(o['ytd_profit_variance'])} already in YTD actuals, "
                       f"{fmt_signed(rest)} from the open months.",
                       color=INK, sz=1300, name="OutlookCallout"))

    shapes.append(_box(_emu(0.45), _emu(4.02), _emu(12.4), _emu(0.30),
                       "Top outlook variance drivers", color=NAVY, sz=1400, bold=True, name="DriverLabel"))
    drivers = [l for l in o["lines"] if _round_away(l["variance"]) != 0][:DRIVER_N]
    if not drivers:
        shapes.append(_box(_emu(0.45), _emu(4.40), _emu(12.4), _emu(0.40),
                           "No line item has a full-year outlook variance.",
                           color=INK, sz=1400, name="NoDrivers"))
    else:
        labels = ["Line item", "FY budget", "FY outlook", "Variance $", "F/U", "Basis"]
        aligns = ["l", "r", "r", "r", "ctr", "l"]
        dcols = [_emu(4.3), _emu(1.6), _emu(1.6), _emu(1.7), _emu(0.7), _emu(2.45)]
        drows = [_hdr_cells(labels, aligns)]
        for i, l in enumerate(drivers):
            fill = PAPER if i % 2 else WHITE
            tone = GOOD if l["favorable"] else BAD
            drows.append([
                _cell(f"{l['department']}  ·  {l['account']}", fill=fill, sz=1100),
                _cell(fmt_money(l["fy_budget"]), fill=fill, align="r", sz=1100),
                _cell(fmt_money(l["fy_outlook"]), fill=fill, align="r", sz=1100),
                _cell(fmt_signed(l["variance"]), fill=fill, color=tone, bold=True, align="r", sz=1100),
                _cell(_fu(l["favorable"]), fill=GOOD_BG if l["favorable"] else BAD_BG, color=tone,
                      bold=True, align="ctr", sz=1100),
                _cell(_basis(l, o["trailing_months"]), fill=fill, sz=1100),
            ])
        shapes.append(_table(_emu(0.45), _emu(4.38), sum(dcols), _emu(0.34) * len(drows),
                             dcols, drows, "Drivers"))
    return {"title": "Full-Year Outlook", "shapes": shapes}


def _outlook_row(label, budget, outlook, good, bold=False):
    var = outlook - budget
    fill = BAND if bold else WHITE
    tone = GOOD if good else BAD
    return [
        _cell(label, fill=fill, bold=bold, sz=1200),
        _cell(fmt_money(budget), fill=fill, bold=bold, align="r", sz=1200),
        _cell(fmt_money(outlook), fill=fill, bold=bold, align="r", sz=1200),
        _cell(fmt_signed(var), fill=fill, color=tone, bold=True, align="r", sz=1200),
        _cell(fmt_pct(_pct_of(var, budget)), fill=fill, color=tone, align="r", sz=1200),
        _cell(_fu(good), fill=GOOD_BG if good else BAD_BG, color=tone, bold=True, align="ctr", sz=1200),
    ]


def _basis(line: dict, trailing: int) -> str:
    n = min(trailing, line["closed_months"])
    if line["basis"] == "trend" and line.get("ratio") is not None:
        return f"trend {fmt_ratio(line['ratio'])}, last {n} mo"
    if line["basis"] == "budget":
        return "no actuals yet, at budget"
    return f"run-rate, last {n} mo"


def _slide_path(outlook, period, page, pages) -> dict:
    shapes = _header("Monthly Operating Profit", period, page, pages)
    shapes.append(_box(_emu(0.45), _emu(1.12), _emu(12.4), _emu(0.32),
                       "Closed months show actual profit; open months show the forecast.",
                       color=MUTED, sz=1200, name="PathNote"))
    labels = ["Month", "Budget profit", "Actual profit", "Forecast profit", "Status"]
    aligns = ["l", "r", "r", "r", "l"]
    cols = [_emu(2.2), _emu(2.4), _emu(2.4), _emu(2.4), _emu(2.4)]
    rows = [_hdr_cells(labels, aligns)]
    months = outlook["months"]
    for i, m in enumerate(months):
        fill = PAPER if i % 2 else WHITE
        opened = m["actual_profit"] is None
        rows.append([
            _cell(m["month"], fill=fill, sz=1100),
            _cell(fmt_money(m["budget_profit"]), fill=fill, align="r", sz=1100),
            _cell("—" if opened else fmt_money(m["actual_profit"]), fill=fill, align="r", sz=1100),
            _cell(fmt_money(m["forecast_profit"]) if opened else "—", fill=fill, align="r", sz=1100),
            _cell("Forecast" if opened else "Actual", fill=fill, color=MUTED, sz=1100),
        ])
    # Fit the table above the footer. 12 months is the usual case.
    top, bottom = _emu(1.52), _emu(6.95)
    rh = min(_emu(0.34), (bottom - top) // max(len(rows), 1))
    shapes.append(_table(_emu(0.45), top, sum(cols), rh * len(rows), cols, rows, "Path"))
    return {"title": "Monthly Operating Profit", "shapes": shapes}


def build_slides(lines: list[dict], pvm: list[dict], outlook: dict | None, commentary: str,
                 meta: dict) -> list[dict]:
    """Slide model from the same plain dicts the Excel export and the web demo use.

    ``commentary`` is accepted so the call matches the Excel report; the slides use the
    computed figures, which stay short enough to read in a meeting.
    """
    del commentary  # the deck is built from the numbers; the narrative lives in the Excel report
    months = sorted({l["month"] for l in lines})
    period = _period(months)
    kinds = ["summary", "variances"]
    if pvm:
        kinds.append("pvm")
    if outlook:
        kinds += ["outlook", "path"]
    pages = len(kinds)
    slides = []
    for i, kind in enumerate(kinds, start=1):
        if kind == "summary":
            slides.append(_slide_summary(lines, meta, period, i, pages))
        elif kind == "variances":
            slides.append(_slide_variances(lines, meta, period, i, pages))
        elif kind == "pvm":
            slides.append(_slide_pvm(pvm, period, i, pages))
        elif kind == "outlook":
            slides.append(_slide_outlook(outlook, period, i, pages))
        else:
            slides.append(_slide_path(outlook, period, i, pages))
    return slides


def build_pptx_report(lines: Iterable[VarianceLine], **kw) -> list[dict]:
    """Slides for the report on closed months. Keyword args match ``export_pptx``."""
    d = report_inputs(lines, **kw)
    return build_slides(d["lines"], d["pvm"], d["outlook"], d["commentary"], d["meta"])


# ---------------------------------------------------------------- PresentationML writer

def _text(s: str) -> str:
    return escape(_BAD_CHARS.sub("", s))


def _runs(text: str, sz: int, bold: bool, color: str, align: str) -> str:
    b = ' b="1"' if bold else ""
    algn = f' algn="{align}"' if align and align != "l" else ""
    paras = []
    for line in str(text).split("\n"):
        run = ""
        if line:
            run = (f'<a:r><a:rPr lang="en-US" sz="{sz}"{b} dirty="0">'
                   f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
                   f'<a:latin typeface="Calibri"/></a:rPr>'
                   f'<a:t xml:space="preserve">{_text(line)}</a:t></a:r>')
        paras.append(f"<a:p><a:pPr{algn}/>{run}</a:p>" if algn else f"<a:p>{run}</a:p>")
    return "".join(paras) or "<a:p/>"


def _shape_xml(sid: int, sh: dict) -> str:
    fill = (f'<a:solidFill><a:srgbClr val="{sh["fill"]}"/></a:solidFill>' if sh.get("fill")
            else "<a:noFill/>")
    return (
        f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{_text(sh["name"])}"/>'
        f'<p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
        f'<p:spPr><a:xfrm><a:off x="{sh["x"]}" y="{sh["y"]}"/>'
        f'<a:ext cx="{sh["w"]}" cy="{sh["h"]}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{fill}<a:ln><a:noFill/></a:ln></p:spPr>'
        f'<p:txBody><a:bodyPr wrap="square" lIns="45720" tIns="22860" rIns="45720" bIns="22860" '
        f'anchor="{sh["anchor"]}"/><a:lstStyle/>'
        f'{_runs(sh["text"], sh["sz"], sh["b"], sh["color"], sh["align"])}</p:txBody></p:sp>'
    )


def _tc_xml(cell: dict) -> str:
    borders = "".join(
        f'<a:{edge} w="6350" cap="flat" cmpd="sng" algn="ctr">'
        f'<a:solidFill><a:srgbClr val="{LINE}"/></a:solidFill><a:prstDash val="solid"/></a:{edge}>'
        for edge in ("lnL", "lnR", "lnT", "lnB"))
    return (
        f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/>'
        f'{_runs(cell["text"], cell["sz"], cell["b"], cell["color"], cell["align"])}</a:txBody>'
        f'<a:tcPr marL="72000" marR="72000" marT="36000" marB="36000" anchor="ctr">'
        f'{borders}<a:solidFill><a:srgbClr val="{cell["fill"]}"/></a:solidFill></a:tcPr></a:tc>'
    )


def _table_xml(sid: int, sh: dict) -> str:
    nrows = len(sh["rows"])
    rh = sh["h"] // nrows if nrows else sh["h"]
    grid = "".join(f'<a:gridCol w="{w}"/>' for w in sh["cols"])
    body = []
    for row in sh["rows"]:
        body.append(f'<a:tr h="{rh}">' + "".join(_tc_xml(c) for c in row) + "</a:tr>")
    return (
        f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{sid}" name="{_text(sh["name"])}"/>'
        f'<p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
        f'<p:xfrm><a:off x="{sh["x"]}" y="{sh["y"]}"/><a:ext cx="{sh["w"]}" cy="{sh["h"]}"/></p:xfrm>'
        f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
        f'<a:tbl><a:tblPr/><a:tblGrid>{grid}</a:tblGrid>{"".join(body)}</a:tbl>'
        f"</a:graphicData></a:graphic></p:graphicFrame>"
    )


def slide_xml(slide: dict) -> str:
    parts = [
        XML,
        f'<p:sld xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"><p:cSld>'
        f'<p:bg><p:bgPr><a:solidFill><a:srgbClr val="{WHITE}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
        "<p:spTree><p:nvGrpSpPr><p:cNvPr id=\"1\" name=\"\"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>"
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>',
    ]
    sid = 2
    for sh in slide["shapes"]:
        parts.append(_table_xml(sid, sh) if sh["t"] == "table" else _shape_xml(sid, sh))
        sid += 1
    parts.append("</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>")
    return "".join(parts)


THEME_XML = (
    XML + f'<a:theme xmlns:a="{NS_A}" name="Variance Analyst">'
    "<a:themeElements><a:clrScheme name=\"Office\">"
    '<a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1>'
    '<a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1>'
    '<a:dk2><a:srgbClr val="1F497D"/></a:dk2><a:lt2><a:srgbClr val="EEECE1"/></a:lt2>'
    '<a:accent1><a:srgbClr val="1B3A5F"/></a:accent1><a:accent2><a:srgbClr val="0E7A45"/></a:accent2>'
    '<a:accent3><a:srgbClr val="B42318"/></a:accent3><a:accent4><a:srgbClr val="C4A35A"/></a:accent4>'
    '<a:accent5><a:srgbClr val="4BACC6"/></a:accent5><a:accent6><a:srgbClr val="F79646"/></a:accent6>'
    '<a:hlink><a:srgbClr val="0000FF"/></a:hlink><a:folHlink><a:srgbClr val="800080"/></a:folHlink>'
    "</a:clrScheme><a:fontScheme name=\"Office\">"
    '<a:majorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>'
    '<a:minorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont>'
    "</a:fontScheme><a:fmtScheme name=\"Office\"><a:fillStyleLst>"
    '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst><a:lnStyleLst>'
    '<a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln>'
    '<a:ln w="25400"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln>'
    '<a:ln w="38100"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln>'
    "</a:lnStyleLst><a:effectStyleLst>"
    "<a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle>"
    "<a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst><a:bgFillStyleLst>"
    '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    "</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>"
)

MASTER_XML = (
    XML + f'<p:sldMaster xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"><p:cSld><p:spTree>'
    '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
    '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
    '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld>'
    '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
    'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
    '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>'
)

LAYOUT_XML = (
    XML + f'<p:sldLayout xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}" type="blank" preserve="1">'
    '<p:cSld name="Blank"><p:spTree>'
    '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
    '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
    '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld>'
    "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>"
)

PRES_PROPS = XML + f'<p:presentationPr xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"/>'
VIEW_PROPS = XML + f'<p:viewPr xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}"/>'
TABLE_STYLES = XML + f'<a:tblStyleLst xmlns:a="{NS_A}" def="{{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}}"/>'


def _rels(pairs: list[tuple[str, str, str]]) -> str:
    body = "".join(f'<Relationship Id="{i}" Type="{NS_R}/{kind}" Target="{target}"/>'
                   for i, kind, target in pairs)
    return XML + f'<Relationships xmlns="{NS_REL}">{body}</Relationships>'


def pptx_parts(slides: list[dict]) -> list[tuple[str, str]]:
    """(path, xml) for every file in the .pptx zip, in order."""
    n = len(slides)
    overrides = [
        ("/ppt/presentation.xml", "presentationml.presentation.main+xml"),
        ("/ppt/slideMasters/slideMaster1.xml", "presentationml.slideMaster+xml"),
        ("/ppt/slideLayouts/slideLayout1.xml", "presentationml.slideLayout+xml"),
        ("/ppt/theme/theme1.xml", "theme+xml"),
        ("/ppt/presProps.xml", "presentationml.presProps+xml"),
        ("/ppt/viewProps.xml", "presentationml.viewProps+xml"),
        ("/ppt/tableStyles.xml", "presentationml.tableStyles+xml"),
    ]
    ct = [XML, '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
          '<Default Extension="xml" ContentType="application/xml"/>']
    for part, kind in overrides:
        prefix = "application/vnd.openxmlformats-officedocument."
        ct.append(f'<Override PartName="{part}" ContentType="{prefix}{kind}"/>')
    for i in range(n):
        ct.append(f'<Override PartName="/ppt/slides/slide{i + 1}.xml" '
                  'ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>')
    ct.append("</Types>")

    sld_ids = "".join(f'<p:sldId id="{256 + i}" r:id="rId{6 + i}"/>' for i in range(n))
    presentation = (
        XML + f'<p:presentation xmlns:a="{NS_A}" xmlns:r="{NS_R}" xmlns:p="{NS_P}">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
        f"<p:sldIdLst>{sld_ids}</p:sldIdLst>"
        f'<p:sldSz cx="{SW}" cy="{SH}" type="screen16x9"/>'
        '<p:notesSz cx="6858000" cy="9144000"/></p:presentation>'
    )
    pres_rels = [("rId1", "slideMaster", "slideMasters/slideMaster1.xml"),
                 ("rId2", "presProps", "presProps.xml"),
                 ("rId3", "viewProps", "viewProps.xml"),
                 ("rId4", "theme", "theme/theme1.xml"),
                 ("rId5", "tableStyles", "tableStyles.xml")]
    pres_rels += [(f"rId{6 + i}", "slide", f"slides/slide{i + 1}.xml") for i in range(n)]

    parts = [
        ("[Content_Types].xml", "".join(ct)),
        ("_rels/.rels", XML + f'<Relationships xmlns="{NS_REL}">'
         f'<Relationship Id="rId1" Type="{NS_R}/officeDocument" Target="ppt/presentation.xml"/>'
         "</Relationships>"),
        ("ppt/presentation.xml", presentation),
        ("ppt/_rels/presentation.xml.rels", _rels(pres_rels)),
        ("ppt/slideMasters/slideMaster1.xml", MASTER_XML),
        ("ppt/slideMasters/_rels/slideMaster1.xml.rels",
         _rels([("rId1", "slideLayout", "../slideLayouts/slideLayout1.xml"),
                ("rId2", "theme", "../theme/theme1.xml")])),
        ("ppt/slideLayouts/slideLayout1.xml", LAYOUT_XML),
        ("ppt/slideLayouts/_rels/slideLayout1.xml.rels",
         _rels([("rId1", "slideMaster", "../slideMasters/slideMaster1.xml")])),
        ("ppt/theme/theme1.xml", THEME_XML),
        ("ppt/presProps.xml", PRES_PROPS),
        ("ppt/viewProps.xml", VIEW_PROPS),
        ("ppt/tableStyles.xml", TABLE_STYLES),
    ]
    for i, slide in enumerate(slides):
        parts.append((f"ppt/slides/slide{i + 1}.xml", slide_xml(slide)))
        parts.append((f"ppt/slides/_rels/slide{i + 1}.xml.rels",
                      _rels([("rId1", "slideLayout", "../slideLayouts/slideLayout1.xml")])))
    return parts


def pptx_bytes(slides: list[dict]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, xml in pptx_parts(slides):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, xml.encode("utf-8"))
    return buf.getvalue()


def build_pptx_bytes(lines: Iterable[VarianceLine], *, run_rate_months: int = DEFAULT_MIN_MONTHS,
                     outlook: Outlook | None = None, commentary: str | None = None,
                     pct_threshold: float | None = None, abs_threshold: float | None = None) -> bytes:
    """Return the MBR deck as .pptx bytes. Keyword args match ``export_pptx``."""
    slides = build_pptx_report(lines, run_rate_months=run_rate_months, outlook=outlook,
                               commentary=commentary, pct_threshold=pct_threshold,
                               abs_threshold=abs_threshold)
    return pptx_bytes(slides)


def export_pptx(lines: Iterable[VarianceLine], path: str | Path, *,
                run_rate_months: int = DEFAULT_MIN_MONTHS, outlook: Outlook | None = None,
                commentary: str | None = None, pct_threshold: float | None = None,
                abs_threshold: float | None = None) -> Path:
    """Write the MBR deck to ``path`` (.pptx)."""
    path = Path(path)
    path.write_bytes(build_pptx_bytes(lines, run_rate_months=run_rate_months, outlook=outlook,
                                      commentary=commentary, pct_threshold=pct_threshold,
                                      abs_threshold=abs_threshold))
    return path
