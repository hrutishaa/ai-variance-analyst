"""Rolling forecast: a full-year outlook from YTD actuals and the recent trend.

Put the whole year's plan in the CSV and leave ``actual`` blank for months that have not closed
yet (open months). For every line item (department + account) the outlook is::

    full-year outlook = YTD actuals (closed months) + forecast for the open months

Two methods for the open months, both driven by the item's last ``trailing_months`` closed months:

* ``trend`` (default): open-month budget x (trailing actual / trailing budget). Keeps the plan's
  phasing (growth, seasonality) but scales it by how the item is really running against plan.
  When the trailing budget is 0 the ratio is undefined, so the item falls back to run-rate.
* ``run-rate``: every open month = the average actual of the trailing months (flat run rate).

Items with no closed months yet keep their budget (``basis = "budget"``). Every open month must
come after the latest closed month; a blank actual in the middle of closed months is rejected.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Iterable

TREND = "trend"
RUN_RATE = "run-rate"
METHODS = (TREND, RUN_RATE)
DEFAULT_TRAILING = 3


@dataclass(frozen=True)
class ForecastLine:
    department: str
    account: str
    account_type: str
    closed_months: int
    open_months: int
    ytd_budget: float
    ytd_actual: float
    remaining_budget: float
    remaining_forecast: float
    fy_budget: float
    fy_outlook: float
    variance: float            # fy_outlook - fy_budget
    favorable: bool
    basis: str                 # "trend" | "run-rate" | "budget" (what the open months were based on)
    ratio: float | None        # trailing actual / trailing budget (trend basis only)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Outlook:
    method: str
    trailing_months: int
    through: str                      # latest closed month
    open_months: tuple[str, ...]
    lines: tuple[ForecastLine, ...]   # sorted by |variance|, largest first
    months: tuple[dict, ...]          # per month: budget / actual / forecast operating profit
    revenue_budget: float
    revenue_outlook: float
    expense_budget: float
    expense_outlook: float
    profit_budget: float
    profit_outlook: float
    profit_variance: float
    ytd_profit_variance: float

    def to_dict(self) -> dict:
        d = asdict(self)
        d["lines"] = [l.to_dict() for l in self.lines]
        return d


def has_open_months(rows: Iterable[dict]) -> bool:
    return any(r["actual"] is None for r in rows)


def _sign(r: dict) -> int:
    return 1 if r["account_type"] == "revenue" else -1


def forecast_full_year(rows: Iterable[dict], method: str = TREND,
                       trailing_months: int = DEFAULT_TRAILING) -> Outlook:
    """Full-year outlook from rows returned by ``load_csv`` (closed and open months)."""
    if method not in METHODS:
        raise ValueError(f"method must be one of {METHODS}, got {method!r}")
    if trailing_months < 1:
        raise ValueError("trailing_months must be at least 1")
    rows = list(rows)
    closed = sorted({r["month"] for r in rows if r["actual"] is not None})
    opened = sorted({r["month"] for r in rows if r["actual"] is None})
    if not closed:
        raise ValueError("no closed months: fill in actuals for at least one month")
    if not opened:
        raise ValueError("no open months: add budget rows with a blank actual for the months to forecast")
    through = closed[-1]
    early = [m for m in opened if m <= through]
    if early:
        raise ValueError(f"blank actual in {early[0]}, but {through} is closed; open months must come after "
                         "the latest closed month")

    # line item -> month -> [budget, actual or None]; duplicate rows for a month are summed
    items: dict[tuple[str, str], dict] = {}
    types: dict[tuple[str, str], str] = {}
    for r in rows:
        key = (r["department"], r["account"])
        types.setdefault(key, r["account_type"])
        cell = items.setdefault(key, {}).setdefault(r["month"], [0.0, None])
        cell[0] += r["budget"]
        if r["actual"] is not None:
            cell[1] = (cell[1] or 0.0) + r["actual"]

    out: list[ForecastLine] = []
    fc_by_month: dict[str, float] = {}  # forecast profit per open month
    for key, months in items.items():
        atype, sign = types[key], (1 if types[key] == "revenue" else -1)
        c = sorted(m for m, v in months.items() if v[1] is not None)
        o = sorted(m for m, v in months.items() if v[1] is None)
        trail = c[-trailing_months:]
        tb = sum(months[m][0] for m in trail)
        ta = sum(months[m][1] for m in trail)
        ratio = None
        if not trail:
            basis = "budget"
            fc = {m: months[m][0] for m in o}
        elif method == TREND and tb != 0:
            basis, ratio = TREND, ta / tb
            fc = {m: months[m][0] * ratio for m in o}
        else:
            basis = RUN_RATE
            fc = {m: ta / len(trail) for m in o}
        for m, v in fc.items():
            fc_by_month[m] = fc_by_month.get(m, 0.0) + sign * v
        ytd_b = sum(months[m][0] for m in c)
        ytd_a = sum(months[m][1] for m in c)
        rem_b = sum(months[m][0] for m in o)
        rem_f = sum(fc.values())
        fy_b, fy_o = ytd_b + rem_b, ytd_a + rem_f
        var = fy_o - fy_b
        out.append(ForecastLine(key[0], key[1], atype, len(c), len(o), ytd_b, ytd_a, rem_b, rem_f,
                                fy_b, fy_o, var, var >= 0 if atype == "revenue" else var <= 0, basis, ratio))
    out.sort(key=lambda l: (-abs(l.variance), l.department, l.account))

    month_rows = []
    for m in sorted(set(closed) | set(opened)):
        mb = sum(_sign(r) * r["budget"] for r in rows if r["month"] == m)
        ma = sum(_sign(r) * r["actual"] for r in rows if r["month"] == m and r["actual"] is not None)
        is_open = m in opened
        month_rows.append({"month": m, "budget_profit": mb, "actual_profit": None if is_open else ma,
                           "forecast_profit": fc_by_month.get(m, 0.0) if is_open else None})

    tot = lambda t, k: sum(getattr(l, k) for l in out if l.account_type == t)  # noqa: E731
    rb, ro = tot("revenue", "fy_budget"), tot("revenue", "fy_outlook")
    eb, eo = tot("expense", "fy_budget"), tot("expense", "fy_outlook")
    ytd_pv = sum((1 if l.account_type == "revenue" else -1) * (l.ytd_actual - l.ytd_budget) for l in out)
    return Outlook(method, trailing_months, through, tuple(opened), tuple(out), tuple(month_rows),
                   rb, ro, eb, eo, rb - eb, ro - eo, (ro - eo) - (rb - eb), ytd_pv)
