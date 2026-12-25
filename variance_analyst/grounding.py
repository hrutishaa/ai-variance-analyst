"""Numeric grounding: every figure in the commentary must come from the computed facts.

The optional LLM rewrite is instructed to use only numbers that appear in the rule-based
facts. This module checks that claim. It extracts dollar amounts, percentages, unit counts
and streak counts from commentary text, builds the allowed-number set from the variance
report, and flags any claim that does not match a fact within the rounding tolerance of
the displayed precision.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from .core import VarianceLine, rollup, summarize
from .forecast import Outlook
from .pvm import decompose_pvm
from .runrate import DEFAULT_MIN_MONTHS, detect_run_rate

# Dates, fiscal labels, quarters and numbered-list markers are not financial claims.
_IGNORE = re.compile(
    r"\b\d{4}-\d{2}(?:-\d{2})?\b"          # 2026-01, 2026-01-15
    r"|\bFY\s*\d{2,4}\b"                  # FY2026, FY 26
    r"|\bQ[1-4]\b"                        # Q1
    r"|(?:^|(?<=\n))\s*\d+[.)]\s"         # 1. / 2) list markers
    r"|\b(?:19|20)\d{2}\b",               # bare years
    re.IGNORECASE,
)
_CURRENCY = re.compile(
    r"(?<![A-Za-z0-9.])"
    r"(?P<sign1>[+-])?"
    r"\$"
    r"(?P<sign2>[+-])?"
    r"(?P<num>\d{1,3}(?:,\d{3})+|\d+)"
    r"(?:\.(?P<frac>\d+))?"
    r"(?P<suf>[KMBkmb])?"
    r"(?![A-Za-z0-9])"
)
_PERCENT = re.compile(
    r"(?<![A-Za-z0-9.])(?P<sign>[+-])?(?P<num>\d+(?:\.\d+)?)%"
)
_UNITS = re.compile(
    r"(?<![A-Za-z0-9.])(?P<num>\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\s+units\b",
    re.IGNORECASE,
)
_UNITS_VS = re.compile(
    r"units(?:\s+sold)?\s+vs\s+(?P<num>\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\b",
    re.IGNORECASE,
)
_MONTHS = re.compile(
    r"(?<![A-Za-z0-9.])(?P<num>\d+)\s*\+?\s*(?:consecutive\s+)?months?\b"
    r"|(?<![A-Za-z0-9.])(?P<num2>\d+)-month\b",
    re.IGNORECASE,
)
_OF_LINES = re.compile(
    r"(?<![A-Za-z0-9.])(?P<a>\d+)\s+of\s+(?P<b>\d+)\s+lines\b",
    re.IGNORECASE,
)
_SCALE = {"": 1.0, "K": 1_000.0, "M": 1_000_000.0, "B": 1_000_000_000.0}


@dataclass(frozen=True)
class NumericClaim:
    raw: str
    value: float
    kind: str                 # "currency" | "percent" | "count"
    start: int
    end: int
    signed: bool = False
    scale: float = 1.0
    decimals: int = 0
    grounded: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class FactSet:
    currency: tuple[float, ...]
    percent: tuple[float, ...]
    count: tuple[float, ...]

    def to_dict(self) -> dict:
        return {"currency": list(self.currency), "percent": list(self.percent), "count": list(self.count)}


@dataclass(frozen=True)
class GroundingResult:
    passed: bool
    checked_claims: tuple[NumericClaim, ...]
    ungrounded_claims: tuple[NumericClaim, ...]
    grounding_rate: float

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "checked_claims": [c.to_dict() for c in self.checked_claims],
            "ungrounded_claims": [c.to_dict() for c in self.ungrounded_claims],
            "grounding_rate": self.grounding_rate,
        }


def _ignored_spans(text: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in _IGNORE.finditer(text)]


def _overlaps(start: int, end: int, spans: list[tuple[int, int]]) -> bool:
    return any(start < b and end > a for a, b in spans)


def _parse_number(num: str, frac: str | None) -> tuple[float, int]:
    raw = num.replace(",", "") + (("." + frac) if frac else "")
    decimals = len(frac) if frac else 0
    return float(raw), decimals


def extract_claims(text: str) -> list[NumericClaim]:
    """Pull currency, percent and count claims out of commentary. Dates and list markers are skipped."""
    ignored = _ignored_spans(text)
    taken: list[tuple[int, int]] = list(ignored)
    claims: list[NumericClaim] = []

    def add(raw: str, value: float, kind: str, start: int, end: int, signed: bool,
            scale: float, decimals: int) -> None:
        if _overlaps(start, end, taken):
            return
        taken.append((start, end))
        claims.append(NumericClaim(raw, value, kind, start, end, signed, scale, decimals))

    for m in _CURRENCY.finditer(text):
        mag, decimals = _parse_number(m.group("num"), m.group("frac"))
        suf = (m.group("suf") or "").upper()
        scale = _SCALE[suf]
        sign = m.group("sign1") or m.group("sign2") or ""
        value = mag * scale * (-1 if sign == "-" else 1)
        add(m.group(0), value, "currency", m.start(), m.end(), bool(sign), scale, decimals)

    for m in _PERCENT.finditer(text):
        raw_num = m.group("num")
        decimals = len(raw_num.split(".")[1]) if "." in raw_num else 0
        mag = float(raw_num)
        sign = m.group("sign") or ""
        value = mag * (-1 if sign == "-" else 1)
        add(m.group(0), value, "percent", m.start(), m.end(), bool(sign), 1.0, decimals)

    for rx in (_UNITS, _UNITS_VS):
        for m in rx.finditer(text):
            start, end = m.start("num"), m.end("num")
            mag, decimals = _parse_number(m.group("num"), None)
            add(m.group("num"), mag, "count", start, end, False, 1.0, decimals)

    for m in _MONTHS.finditer(text):
        if m.group("num") is not None:
            raw, start, end = m.group("num"), m.start("num"), m.end("num")
        else:
            raw, start, end = m.group("num2"), m.start("num2"), m.end("num2")
        add(raw, float(raw), "count", start, end, False, 1.0, 0)

    for m in _OF_LINES.finditer(text):
        for g in ("a", "b"):
            raw, start, end = m.group(g), m.start(g), m.end(g)
            add(raw, float(raw), "count", start, end, False, 1.0, 0)

    claims.sort(key=lambda c: c.start)
    return claims


def _add_money(out: list[float], *values: float | None) -> None:
    for v in values:
        if v is None:
            continue
        out.append(float(v))
        out.append(abs(float(v)))


def _add_pct(out: list[float], *values: float | None) -> None:
    for v in values:
        if v is None:
            continue
        out.append(float(v))
        out.append(abs(float(v)))
        # also keep the "already in percent points" form so 12.4 matches 12.4%
        out.append(float(v) * 100.0)
        out.append(abs(float(v)) * 100.0)


def _add_count(out: list[float], *values: float | None) -> None:
    for v in values:
        if v is None:
            continue
        out.append(float(v))


def collect_facts(lines: list[VarianceLine], run_rate_months: int = DEFAULT_MIN_MONTHS,
                  outlook: Outlook | None = None) -> FactSet:
    """Allowed numbers from the computed variance report (and PVM / outlook when present)."""
    currency: list[float] = []
    percent: list[float] = []
    count: list[float] = []

    s = summarize(lines)
    rev_var = s["revenue_actual"] - s["revenue_budget"]
    exp_var = s["expense_actual"] - s["expense_budget"]
    _add_money(currency, s["revenue_budget"], s["revenue_actual"], rev_var,
               s["expense_budget"], s["expense_actual"], exp_var,
               s["profit_budget"], s["profit_actual"], s["profit_variance"], 0.0)
    _add_pct(percent,
             None if s["revenue_budget"] == 0 else rev_var / abs(s["revenue_budget"]),
             None if s["expense_budget"] == 0 else exp_var / abs(s["expense_budget"]),
             None if s["profit_budget"] == 0 else s["profit_variance"] / abs(s["profit_budget"]))
    _add_count(count, s["material_count"], s["line_count"], run_rate_months)

    for key in ("department", "account", "month"):
        for row in rollup(lines, key):
            _add_money(currency, row["budget"], row["actual"], row["actual"] - row["budget"], row["net_impact"])

    for ln in lines:
        _add_money(currency, ln.budget, ln.actual, ln.variance)
        _add_pct(percent, ln.variance_pct)
        _add_count(count, ln.budget_units, ln.actual_units)

    if len({ln.month for ln in lines}) >= run_rate_months:
        patterns = detect_run_rate(lines, run_rate_months)
        _add_count(count, sum(p.pattern == "run-rate" for p in patterns),
                   sum(p.pattern == "timing" for p in patterns))
        for p in patterns:
            _add_count(count, p.streak)
            _add_money(currency, p.streak_variance, p.last_material_variance)

    groups = decompose_pvm(lines)
    for g in groups:
        _add_money(currency, g.budget, g.actual, g.variance, g.price_effect, g.volume_effect, g.mix_effect)
        _add_count(count, g.budget_units, g.actual_units)
        for p in g.products:
            _add_money(currency, p.budget, p.actual, p.variance, p.price_effect, p.volume_effect,
                       p.mix_effect, p.budget_price, p.actual_price)
            _add_count(count, p.budget_units, p.actual_units)
            if g.budget_units:
                _add_pct(percent, p.budget_units / g.budget_units)
            if g.actual_units:
                _add_pct(percent, p.actual_units / g.actual_units)

    if outlook is not None:
        o = outlook
        rest = o.profit_variance - o.ytd_profit_variance
        _add_money(currency, o.profit_budget, o.profit_outlook, o.profit_variance, o.ytd_profit_variance, rest,
                   o.revenue_budget, o.revenue_outlook, o.revenue_outlook - o.revenue_budget,
                   o.expense_budget, o.expense_outlook, o.expense_outlook - o.expense_budget)
        _add_pct(percent,
                 None if o.profit_budget == 0 else o.profit_variance / abs(o.profit_budget),
                 None if o.revenue_budget == 0 else (o.revenue_outlook - o.revenue_budget) / abs(o.revenue_budget),
                 None if o.expense_budget == 0 else (o.expense_outlook - o.expense_budget) / abs(o.expense_budget))
        _add_count(count, o.trailing_months)
        for ln in o.lines:
            _add_money(currency, ln.ytd_budget, ln.ytd_actual, ln.remaining_budget, ln.remaining_forecast,
                       ln.fy_budget, ln.fy_outlook, ln.variance)
            _add_pct(percent, ln.ratio)
            _add_count(count, min(o.trailing_months, ln.closed_months) if ln.closed_months else None)
        for m in o.months:
            _add_money(currency, m["budget_profit"], m["actual_profit"], m["forecast_profit"])

    def uniq(xs: list[float]) -> tuple[float, ...]:
        seen: dict[float, None] = {}
        for x in xs:
            seen[round(x, 10)] = None
        return tuple(seen)

    return FactSet(uniq(currency), uniq(percent), uniq(count))


def _tolerance(claim: NumericClaim) -> float:
    """Half a unit in the last displayed place, in the claim's native units."""
    if claim.kind == "percent":
        return 0.5 * 10 ** (-claim.decimals)
    if claim.kind == "count":
        return 0.0
    return 0.5 * claim.scale * 10 ** (-claim.decimals)


def _close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol + 1e-9


def _signed_close(fact: float, claim: float, tol: float, signed: bool) -> bool:
    if signed:
        return _close(fact, claim, tol)
    return _close(abs(fact), abs(claim), tol)


def _claim_matches(claim: NumericClaim, facts: FactSet) -> bool:
    if claim.kind == "count":
        return any(_close(f, claim.value, 1e-9) for f in facts.count)
    tol = _tolerance(claim)
    if claim.kind == "currency":
        display_claim = claim.value / claim.scale
        display_tol = tol / claim.scale
        return any(_signed_close(f / claim.scale, display_claim, display_tol, claim.signed)
                   for f in facts.currency)
    # Percent claims are stored in points (12.4). Facts keep both the ratio (0.124) and points (12.4).
    points, ratio = claim.value, claim.value / 100.0
    ratio_tol = tol / 100.0
    for fact in facts.percent:
        if _signed_close(fact, points, tol, claim.signed) or _signed_close(fact, ratio, ratio_tol, claim.signed):
            return True
        if _signed_close(fact * 100.0, points, tol, claim.signed):
            return True
    return False


def verify_grounding(text: str, lines: list[VarianceLine],
                     run_rate_months: int = DEFAULT_MIN_MONTHS,
                     outlook: Outlook | None = None,
                     facts: FactSet | None = None) -> GroundingResult:
    """Check that every numeric claim in ``text`` matches a computed fact."""
    facts = facts or collect_facts(lines, run_rate_months, outlook)
    checked = []
    for claim in extract_claims(text):
        grounded = _claim_matches(claim, facts)
        checked.append(NumericClaim(claim.raw, claim.value, claim.kind, claim.start, claim.end,
                                    claim.signed, claim.scale, claim.decimals, grounded))
    ungrounded = tuple(c for c in checked if not c.grounded)
    n = len(checked)
    rate = 1.0 if n == 0 else (n - len(ungrounded)) / n
    return GroundingResult(not ungrounded, tuple(checked), ungrounded, rate)


def format_grounding(result: GroundingResult) -> str:
    n, bad = len(result.checked_claims), len(result.ungrounded_claims)
    if result.passed:
        return f"Grounded: {n}/{n} numbers verified"
    shown = ", ".join(c.raw for c in result.ungrounded_claims[:8])
    extra = "" if bad <= 8 else f" (+{bad - 8} more)"
    return f"Ungrounded: {bad}/{n} numbers not in the facts: {shown}{extra}"
