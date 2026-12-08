"""Plain-English variance commentary.

Default: deterministic, rule-based narrative (no API key, reproducible, auditable).
Optional: set OPENAI_API_KEY (any OpenAI-compatible endpoint via OPENAI_BASE_URL) and pass
use_llm=True to have an LLM polish the narrative. The rule-based facts are always passed in
as grounding so the model cannot invent numbers.
"""
from __future__ import annotations

import json
import os
import urllib.request

from .core import VarianceLine, rollup, summarize
from .forecast import TREND, ForecastLine, Outlook
from .pvm import PVMGroup, decompose_pvm
from .runrate import DEFAULT_MIN_MONTHS, RUN_RATE, TIMING, detect_run_rate

DRIVER_HINTS = {
    "salaries": "headcount timing (hires landing earlier/later than plan) or merit/bonus accruals",
    "contractors": "use of contractors to backfill open roles or accelerate projects",
    "cloud": "usage growth, untagged resources, or reserved-instance coverage gaps",
    "software": "new SaaS seats or annual renewals hitting earlier than phased",
    "marketing": "campaign spend timing or a shift between paid channels",
    "travel": "event and customer-visit volume",
    "events": "conference sponsorships or event costs landing in a different month than planned",
    "subscription": "new-logo bookings, expansion, or churn versus plan",
    "services": "implementation project timing and utilization",
    "rent": "facility changes or lease escalations",
    "commission": "bookings mix and accelerators tied to revenue performance",
}


def fmt_money(x: float) -> str:
    sign = "-" if x < 0 else ""
    x = abs(x)
    if x >= 1_000_000:
        return f"{sign}${x/1_000_000:.2f}M"
    if x >= 1_000:
        return f"{sign}${x/1_000:.1f}K"
    return f"{sign}${x:,.0f}"


def fmt_signed(x: float) -> str:
    """fmt_money with an explicit + for positive amounts (bridge-style)."""
    return ("+" if x > 0 else "") + fmt_money(x) if round(x) != 0 else "$0"


def _pvm_detail(g: PVMGroup) -> str:
    effects = {"price": g.price_effect, "volume": g.volume_effect, "mix": g.mix_effect}
    biggest = max(effects, key=lambda k: abs(effects[k]))
    if biggest == "price":
        p = max(g.products, key=lambda p: abs(p.price_effect))
        why = f"{p.account} averaged ${p.actual_price:,.2f} per unit vs ${p.budget_price:,.2f} budget"
    elif biggest == "volume":
        why = f"{g.actual_units:,.0f} units sold vs {g.budget_units:,.0f} budget"
    else:
        p = max(g.products, key=lambda p: abs(p.mix_effect))
        a_share = p.actual_units / g.actual_units if g.actual_units else 0.0
        b_share = p.budget_units / g.budget_units if g.budget_units else 0.0
        why = f"{p.account} was {a_share:.0%} of units vs {b_share:.0%} in budget"
    return f"Largest effect: {biggest} ({why})."


def pvm_section(lines: list[VarianceLine], top_n: int = 5) -> str:
    """Price / volume / mix paragraph for revenue lines with units. Empty when there are none."""
    groups = decompose_pvm(lines)
    if not groups:
        return ""
    out = [f"Price / volume / mix (revenue lines with units, {groups[0].period}):"]
    for g in groups[:top_n]:
        out.append(f"- {g.department}: revenue {fmt_money(g.actual)} vs budget {fmt_money(g.budget)} "
                   f"({fmt_signed(g.variance)}). Price {fmt_signed(g.price_effect)}, volume "
                   f"{fmt_signed(g.volume_effect)}, mix {fmt_signed(g.mix_effect)}. {_pvm_detail(g)}")
    return "\n".join(out)


def _forecast_basis(l: ForecastLine, trailing: int) -> str:
    n = min(trailing, l.closed_months)
    if l.basis == TREND:
        return f"running at {l.ratio:.1%} of plan over the last {n} months"
    if l.basis == "budget":
        return "no actuals yet, kept at budget"
    return f"flat at the last {n} months' average"


def outlook_section(outlook: Outlook | None, top_n: int = 5) -> str:
    """Full-year outlook paragraph (YTD actuals + forecast for open months). Empty without an outlook."""
    if outlook is None:
        return ""
    o = outlook
    span = o.open_months[0] if len(o.open_months) == 1 else f"{o.open_months[0]} to {o.open_months[-1]}"
    how = (f"open-month budget x last {o.trailing_months} months' actual/budget ratio" if o.method == TREND
           else f"average of the last {o.trailing_months} months' actuals")
    rest = o.profit_variance - o.ytd_profit_variance
    out = [f"Full-year outlook ({o.method} method: {how}; actuals through {o.through}, forecast {span}):",
           f"- Operating profit outlook {fmt_money(o.profit_outlook)} vs full-year budget {fmt_money(o.profit_budget)} "
           f"({fmt_signed(o.profit_variance)}): {fmt_signed(o.ytd_profit_variance)} already in YTD actuals, "
           f"{fmt_signed(rest)} from the open months.",
           f"- Revenue outlook {fmt_money(o.revenue_outlook)} vs {fmt_money(o.revenue_budget)} budget "
           f"({fmt_signed(o.revenue_outlook - o.revenue_budget)}); expenses {fmt_money(o.expense_outlook)} vs "
           f"{fmt_money(o.expense_budget)} ({fmt_signed(o.expense_outlook - o.expense_budget)})."]
    gaps = [l for l in o.lines if round(l.variance) != 0][:min(3, top_n)]
    for l in gaps:
        out.append(f"- {l.department} {l.account}: {fmt_money(abs(l.variance))} "
                   f"{'favorable' if l.favorable else 'unfavorable'} for the year "
                   f"({_forecast_basis(l, o.trailing_months)}).")
    return "\n".join(out)


def likely_driver(account: str) -> str:
    a = account.lower()
    for key, hint in DRIVER_HINTS.items():
        if key in a:
            return hint
    return "volume, price/rate, or timing differences versus the plan phasing"


def explain_line(l: VarianceLine) -> str:
    direction = "over" if l.variance > 0 else "under"
    tone = "favorable" if l.favorable else "unfavorable"
    pct = "n/a" if l.variance_pct is None else f"{l.variance_pct:+.1%}"
    return (f"{l.department} {l.account} ({l.month}) came in {fmt_money(abs(l.variance))} {direction} budget "
            f"({pct}), {tone}. Likely driver: {likely_driver(l.account)}.")


def run_rate_section(lines: list[VarianceLine], min_months: int = DEFAULT_MIN_MONTHS, top_n: int = 5) -> str:
    """Run-rate vs timing paragraph. Empty when there are fewer months than min_months to compare."""
    if len({l.month for l in lines}) < min_months:
        return ""
    patterns = detect_run_rate(lines, min_months)
    latest = max(l.month for l in lines)
    run_rate = [p for p in patterns if p.pattern == RUN_RATE]
    timing = [p for p in patterns if p.pattern == TIMING]
    out = [f"Run-rate vs timing (material in the same direction for {min_months}+ consecutive months "
           f"through {latest}):"]
    for p in run_rate[:top_n]:
        tone = "favorable" if p.favorable else "unfavorable"
        out.append(f"- {p.department} {p.account}: {tone} for {p.streak} months running "
                   f"({p.streak_months[0]} to {p.streak_months[-1]}, {fmt_money(abs(p.streak_variance))} cumulative); "
                   "likely run-rate, consider re-forecast.")
    if not run_rate:
        out.append("- No run-rate variances; no material variance has repeated through the latest month.")
    reversed_ = [p for p in timing if p.streak == 0]
    fresh = [p for p in timing if p.streak > 0]
    if reversed_:
        names = ", ".join(f"{p.department} {p.account} ({p.last_material_month})" for p in reversed_[:top_n])
        out.append(f"- Timing (did not repeat): {names}. Likely phasing; confirm with budget owners.")
    if fresh:
        names = ", ".join(f"{p.department} {p.account}" for p in fresh[:top_n])
        out.append(f"- New in {latest}: {names}. Watch next month; a repeat makes it run-rate.")
    return "\n".join(out)


def rule_based_commentary(lines: list[VarianceLine], top_n: int = 5,
                          run_rate_months: int = DEFAULT_MIN_MONTHS, outlook: Outlook | None = None) -> str:
    s = summarize(lines)
    pv = s["profit_variance"]
    head = (f"Operating profit was {fmt_money(s['profit_actual'])} vs budget {fmt_money(s['profit_budget'])}, "
            f"{'a favorable' if pv >= 0 else 'an unfavorable'} variance of {fmt_money(abs(pv))}. "
            f"Revenue landed at {fmt_money(s['revenue_actual'])} ({fmt_money(s['revenue_actual']-s['revenue_budget'])} vs plan) "
            f"and expenses at {fmt_money(s['expense_actual'])} ({fmt_money(s['expense_actual']-s['expense_budget'])} vs plan). "
            f"{s['material_count']} of {s['line_count']} lines breached the materiality threshold.")
    material = sorted((l for l in lines if l.material), key=lambda l: -abs(l.variance))[:top_n]
    bullets = "\n".join(f"- {explain_line(l)}" for l in material) or "- No material variances."
    depts = rollup(lines, "department")
    worst, best = depts[0], depts[-1]
    close = (f"By department, {worst['department']} had the largest net drag on profit ({fmt_money(worst['net_impact'])}) "
             f"and {best['department']} the largest net help ({fmt_money(best['net_impact'])}). "
             "Recommended follow-ups: confirm timing items with budget owners, and re-forecast lines "
             f"whose variance repeats for {run_rate_months}+ months.")
    runs = run_rate_section(lines, run_rate_months, top_n)
    runs = f"\n\n{runs}" if runs else ""
    pvm = pvm_section(lines, top_n)
    pvm = f"\n\n{pvm}" if pvm else ""
    fy = outlook_section(outlook, top_n)
    fy = f"\n\n{fy}" if fy else ""
    return f"{head}\n\nTop material variances:\n{bullets}{runs}{pvm}{fy}\n\n{close}"


def llm_commentary(lines: list[VarianceLine], model: str = "gpt-4o-mini",
                   run_rate_months: int = DEFAULT_MIN_MONTHS,
                   outlook: Outlook | None = None) -> str:  # pragma: no cover - network
    key = os.environ["OPENAI_API_KEY"]
    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
    facts = rule_based_commentary(lines, run_rate_months=run_rate_months, outlook=outlook)
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are an FP&A analyst. Rewrite the facts into a concise CFO-ready "
             "variance commentary. Use ONLY numbers present in the facts. Never invent drivers as certain; say 'likely'."},
            {"role": "user", "content": facts},
        ],
        "temperature": 0.2,
    }
    req = urllib.request.Request(f"{base}/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)["choices"][0]["message"]["content"]


def generate_commentary(lines: list[VarianceLine], use_llm: bool = False,
                        run_rate_months: int = DEFAULT_MIN_MONTHS, outlook: Outlook | None = None) -> str:
    """Commentary for closed months; pass ``outlook`` (forecast_full_year) to add the full-year section."""
    if use_llm and os.environ.get("OPENAI_API_KEY"):
        try:
            return llm_commentary(lines, run_rate_months=run_rate_months, outlook=outlook)
        except Exception:  # fall back, never fail the report
            pass
    return rule_based_commentary(lines, run_rate_months=run_rate_months, outlook=outlook)
