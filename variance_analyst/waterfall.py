"""Operating-profit waterfall: budget profit -> largest drivers -> actual profit.

Only closed months reach this module (compute_variances skips open ones). Every closed line is
included, material or not, so the bridge always ties out to actual profit.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Iterable

from .core import VarianceLine

GROUPINGS = ("line", "department", "account")
DEFAULT_TOP = 6

THEMES = {
    "light": {"bg": "#ffffff", "ink": "#172033", "mut": "#536079", "line": "#dce2ec",
              "budget": "#748198", "actual": "#3568d4", "increase": "#1f9d6b", "decrease": "#d95353"},
    "dark": {"bg": "#131a2e", "ink": "#e7ecf7", "mut": "#93a0bd", "line": "#24304d",
             "budget": "#93a0bd", "actual": "#5b8cff", "increase": "#2ecc8f", "decrease": "#ff6b6b"},
}


def build_waterfall(lines: Iterable[VarianceLine], by: str = "line", top: int | None = DEFAULT_TOP,
                    month: str | None = None) -> dict:
    """Build a bridge from budget to actual operating profit.

    by: "line" (department + account), "department" or "account".
    top: number of largest drivers to show; the rest are combined into one bar. None shows all.
    month: one closed month, or None for every closed month.
    """
    if by not in GROUPINGS:
        raise ValueError(f"waterfall grouping must be one of {', '.join(GROUPINGS)}")
    if top is not None and (isinstance(top, bool) or not isinstance(top, int) or top < 1):
        raise ValueError("waterfall top must be a positive integer or None")
    ls = list(lines)
    if month is not None:
        ls = [ln for ln in ls if ln.month == month]
        if not ls:
            raise ValueError(f"no closed actuals for month {month!r}")
    if not ls:
        raise ValueError("no closed months: fill in actuals for at least one month")

    budget = actual = 0.0
    groups: dict[tuple, dict] = {}
    for ln in ls:
        sign = 1 if ln.account_type == "revenue" else -1
        budget += sign * ln.budget
        actual += sign * ln.actual
        impact = sign * (ln.actual - ln.budget)
        if by == "department":
            key = (ln.department,)
            label, detail = ln.department, ""
        elif by == "account":
            key = (ln.account, ln.account_type)
            label, detail = ln.account, ""
        else:
            key = (ln.department, ln.account, ln.account_type)
            label, detail = ln.account, ln.department
        g = groups.setdefault(key, {"key": key, "label": label, "detail": detail, "value": 0.0})
        g["value"] += impact

    # The same account name can be used for both revenue and expense.
    if by != "department":
        counts: dict[tuple, int] = {}
        for g in groups.values():
            pair = (g["label"], g["detail"])
            counts[pair] = counts.get(pair, 0) + 1
        for g in groups.values():
            if counts[(g["label"], g["detail"])] > 1:
                kind = g["key"][-1]
                g["detail"] = f"{g['detail']} · {kind}" if g["detail"] else kind

    items = [g for g in groups.values() if abs(g["value"]) >= 1e-9]
    ranked = sorted(items, key=lambda g: (-abs(g["value"]), g["key"]))
    if top is not None and len(ranked) > top + 1:
        shown, rest = ranked[:top], ranked[top:]
    else:  # a single leftover item is clearer under its own name than as "Other"
        shown, rest = ranked, []
    shown = ([g for g in shown if g["value"] > 0] + [g for g in shown if g["value"] < 0])

    steps: list[dict] = [{"label": "Budget profit", "detail": "", "kind": "budget",
                          "value": budget, "start": 0.0, "end": budget, "count": 1}]
    running = budget

    def add(label: str, detail: str, kind: str, value: float, count: int) -> None:
        nonlocal running
        start = running
        running += value
        steps.append({"label": label, "detail": detail, "kind": kind, "value": value,
                      "start": start, "end": running, "count": count})

    for g in shown:
        add(g["label"], g["detail"], "increase" if g["value"] > 0 else "decrease", g["value"], 1)
    if rest:
        other = 0.0
        for g in rest:
            other += g["value"]
        add("Other items", f"{len(rest)} smaller items", "other", other, len(rest))
    steps.append({"label": "Actual profit", "detail": "", "kind": "actual",
                  "value": actual, "start": 0.0, "end": actual, "count": 1})

    positive = negative = 0.0
    for g in items:
        if g["value"] > 0:
            positive += g["value"]
        else:
            negative += g["value"]
    months = sorted({ln.month for ln in ls})
    period = months[0] if len(months) == 1 else f"{months[0]} to {months[-1]}"
    return {"by": by, "period": period, "profit_budget": budget, "profit_actual": actual,
            "profit_variance": actual - budget, "favorable_total": positive,
            "unfavorable_total": negative, "steps": steps}


def _round(x: float) -> int:
    return math.floor(x + 0.5)


def _fixed1(x: float) -> str:
    n = _round(x * 10)
    return f"{n // 10}.{n % 10}"


def format_money(x: float) -> str:
    a = abs(x)
    if _round(a) == 0:
        return "$0"
    if a >= 999_950_000_000:
        body = "$" + _fixed1(a / 1_000_000_000_000) + "T"
    elif a >= 999_950_000:
        body = "$" + _fixed1(a / 1_000_000_000) + "B"
    elif a >= 999_950:
        body = "$" + _fixed2(a / 1_000_000) + "M"
    elif a >= 999.5:
        body = "$" + _fixed1(a / 1_000) + "K"
    else:
        body = "$" + str(_round(a))
    return ("-" if x < 0 else "") + body


def _fixed2(x: float) -> str:
    n = _round(x * 100)
    return f"{n // 100}.{n % 100:02d}"


def _signed(x: float) -> str:
    s = format_money(x)
    return "+" + s if _round(abs(x)) != 0 and x > 0 else s


def _name(s: dict) -> str:
    if s["kind"] in ("increase", "decrease") and s["detail"]:
        return f"{s['detail']} / {s['label']}"
    return s["label"]


def _value(s: dict) -> str:
    return format_money(s["value"]) if s["kind"] in ("budget", "actual") else _signed(s["value"])


GROUP_NAMES = {"line": "line item", "department": "department", "account": "account"}


def format_waterfall(w: dict) -> str:
    out = [f"Operating profit waterfall ({w['period']}, by {GROUP_NAMES[w['by']]}):"]
    for s in w["steps"]:
        name = _name(s)
        if s["kind"] == "other":
            name += f" ({s['detail']})"
        out.append(f"- {name}: {_value(s)} (running profit {format_money(s['end'])})")
    out.append(f"Favorable drivers {_signed(w['favorable_total'])}; unfavorable drivers "
               f"{_signed(w['unfavorable_total'])}; net {_signed(w['profit_variance'])}.")
    return "\n".join(out)


def _xml(s: str) -> str:
    clean = []
    for ch in str(s):
        c = ord(ch)
        if c in (9, 10, 13) or 32 <= c <= 0xD7FF or 0xE000 <= c <= 0xFFFD or 0x10000 <= c <= 0x10FFFF:
            clean.append(" " if c in (9, 10, 13) else ch)
    s = "".join(clean)
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&#39;"))


def _n(x: float) -> str:
    """One-decimal coordinate, the same in Python and JavaScript."""
    n = _round(abs(x) * 10)
    sign = "-" if x < 0 and n else ""
    return f"{sign}{n // 10}.{n % 10}"


def _short(s: str, limit: int) -> str:
    return s if len(s) <= limit else s[:max(1, limit - 1)] + "…"


def _wrap(s: str, limit: int, max_lines: int = 3) -> list[str]:
    lines: list[str] = []
    cur = ""
    words = s.split(" ")
    for word in words:
        if not word:
            continue
        if not cur:
            cur = word
        elif len(cur) + 1 + len(word) <= limit:
            cur += " " + word
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    if not lines:
        return [""]
    if len(lines) > max_lines:
        lines = lines[:max_lines - 1] + [" ".join(lines[max_lines - 1:])]
    return [_short(ln, limit) for ln in lines]


def _scale(w: dict, zoom: bool) -> tuple[float, float, float]:
    steps = w["steps"]
    values = [steps[0]["end"]] + [s["end"] for s in steps[1:-1]] + [steps[-1]["end"]]
    if not zoom:
        values.append(0.0)
    lo, hi = min(values), max(values)
    if hi - lo < 1e-9:
        spread = abs(hi) * 0.1 if hi != 0 else 1.0
        lo -= spread if lo < 0 else 0
        hi += spread
        if lo > 0 and not zoom:
            lo = 0.0
    span = hi - lo
    raw = span / 5
    power = 10.0 ** math.floor(math.log10(raw))
    frac = raw / power
    tick = power * (1 if frac <= 1 else 2 if frac <= 2 else 2.5 if frac <= 2.5 else 5 if frac <= 5 else 10)
    lower = math.floor(lo / tick) * tick
    upper = math.ceil(hi / tick) * tick
    if zoom:
        # Leave room for labels; keep the axis from crossing zero when the data doesn't.
        if lo > 0 and lower >= lo:
            lower -= tick
        if hi < 0 and upper <= hi:
            upper += tick
    # Headroom for the value label above the highest bar.
    if upper - hi < (upper - lower) * 0.08:
        upper += tick
    if lower == upper:
        upper += tick
    return float(lower), float(upper), float(tick)


def waterfall_svg(w: dict, zoom: bool = True, theme: str = "light") -> str:
    """Standalone SVG chart. Zoom narrows the axis to the profit range; zoom=False includes zero."""
    if theme not in THEMES:
        raise ValueError(f"theme must be one of {', '.join(THEMES)}")
    c = THEMES[theme]
    steps = w["steps"]
    width = max(1000, 110 + len(steps) * 110)
    height = 512
    left, right, top, bottom = 90, width - 24, 112, 386
    lower, upper, tick = _scale(w, zoom)

    def clamp(v: float) -> float:
        return min(upper, max(lower, v))

    def y(v: float) -> float:
        return bottom - (clamp(v) - lower) / (upper - lower) * (bottom - top)

    slot = (right - left) / len(steps)
    bar = min(76.0, slot * 0.62)
    chars = max(10, min(22, math.floor(slot / 7.2)))
    subtitle = (f"{w['period']} · by {GROUP_NAMES[w['by']]} · net change {_signed(w['profit_variance'])}")
    axis_note = ("Axis includes zero" if lower <= 0 <= upper else
                 f"Axis starts at {format_money(lower)}" if lower > 0 else
                 f"Axis ends at {format_money(upper)}")
    desc = format_waterfall(w)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'role="img" aria-labelledby="wf-title wf-desc" font-family="system-ui, -apple-system, Segoe UI, sans-serif">',
        '<title id="wf-title">Operating profit waterfall</title>',
        f'<desc id="wf-desc">{_xml(desc)}</desc>',
        f'<rect x="0" y="0" width="{width}" height="{height}" rx="8" fill="{c["bg"]}"/>',
        f'<text x="24" y="32" font-size="21" font-weight="700" fill="{c["ink"]}">Operating profit: budget to actual</text>',
        f'<text x="24" y="55" font-size="13" fill="{c["mut"]}">{_xml(subtitle)}</text>',
    ]
    legend = [("budget", "Budget"), ("increase", "Favorable"), ("decrease", "Unfavorable"), ("actual", "Actual")]
    lx = 24
    for kind, label in legend:
        out.append(f'<rect x="{lx}" y="70" width="11" height="11" rx="2" fill="{c[kind]}"/>')
        out.append(f'<text x="{lx + 17}" y="80" font-size="12" fill="{c["mut"]}">{label}</text>')
        lx += 100
    out.append(f'<text x="{right}" y="80" text-anchor="end" font-size="12" fill="{c["mut"]}">{_xml(axis_note)}</text>')

    count = _round((upper - lower) / tick)
    for i in range(count + 1):
        v = lower + i * tick
        yy = _n(y(v))
        color = c["mut"] if abs(v) < tick * 1e-6 else c["line"]
        out.append(f'<line x1="{left}" y1="{yy}" x2="{right}" y2="{yy}" stroke="{color}" stroke-width="1"/>')
        out.append(f'<text x="{left - 10}" y="{_n(y(v) + 4)}" text-anchor="end" font-size="11" fill="{c["mut"]}">{format_money(v)}</text>')

    for i, s in enumerate(steps):
        cx = left + slot * (i + 0.5)
        x = cx - bar / 2
        kind = s["kind"]
        color = c[kind] if kind in ("budget", "actual", "increase", "decrease") else (
            c["increase"] if s["value"] > 0 else c["decrease"] if s["value"] < 0 else c["mut"])
        y1, y2 = y(s["start"]), y(s["end"])
        upper_y = min(y1, y2)
        h = abs(y2 - y1)
        tip = f"{_name(s)}: {_value(s)}; running profit {format_money(s['end'])}"
        if kind == "other":
            tip = f"Other items ({s['detail']}): {_value(s)}; running profit {format_money(s['end'])}"
        out.append(f'<g><title>{_xml(tip)}</title>')
        opacity = ' fill-opacity="0.65"' if kind == "other" else ""
        out.append(f'<rect x="{_n(x)}" y="{_n(upper_y)}" width="{_n(bar)}" height="{_n(h)}" rx="2" fill="{color}"{opacity}/>')
        label_size = 11 if len(steps) > 8 else 12
        out.append(f'<text x="{_n(cx)}" y="{_n(max(96, upper_y - 7))}" text-anchor="middle" font-size="{label_size}" '
                   f'font-weight="600" fill="{c["ink"]}">{_value(s)}</text></g>')
        if i < len(steps) - 1:
            nxt = left + slot * (i + 1.5) - bar / 2
            cy = _n(y(s["end"]))
            out.append(f'<line x1="{_n(x + bar)}" y1="{cy}" x2="{_n(nxt)}" y2="{cy}" stroke="{c["mut"]}" '
                       f'stroke-width="1" stroke-dasharray="3 3"/>')
        wrapped = _wrap(s["label"], chars)
        for j, text in enumerate(wrapped):
            out.append(f'<text x="{_n(cx)}" y="{bottom + 22 + j * 15}" text-anchor="middle" font-size="12" '
                       f'fill="{c["ink"]}">{_xml(text)}</text>')
        if s["detail"]:
            out.append(f'<text x="{_n(cx)}" y="{bottom + 22 + len(wrapped) * 15}" text-anchor="middle" font-size="11" '
                       f'fill="{c["mut"]}">{_xml(_short(s["detail"], chars + 2))}</text>')

    out.append(f'<text x="24" y="492" font-size="12" fill="{c["mut"]}">'
               f'Favorable {_signed(w["favorable_total"])} · Unfavorable {_signed(w["unfavorable_total"])} · '
               f'Closed months only; all lines included regardless of materiality.</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def export_waterfall(w: dict, path: str | Path, zoom: bool = True) -> Path:
    p = Path(path)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(waterfall_svg(w, zoom=zoom))
    return p
