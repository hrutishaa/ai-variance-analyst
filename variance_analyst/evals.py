"""Golden eval set: commentary must not state a number that isn't in the facts.

Covers the three bundled samples with (a) rule-based commentary, (b) grounded LLM-style
paraphrases, and (c) adversarial hallucinations. ``python -m variance_analyst.evals``
exits 0 when every rule-based commentary is fully grounded and hallucination-detection
F1 is at least 0.95.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from .commentary import generate_commentary
from .core import compute_variances, load_csv
from .forecast import forecast_full_year, has_open_months
from .grounding import verify_grounding

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
F1_GATE = 0.95

SAMPLES = {
    "main": DATA / "sample_budget_vs_actuals.csv",
    "pvm": DATA / "sample_revenue_pvm.csv",
    "full_year": DATA / "sample_full_year.csv",
}


@dataclass(frozen=True)
class EvalCase:
    name: str
    dataset: str
    kind: str                 # "rule" | "grounded" | "hallucinated"
    commentary: str | None    # None = generate rule-based commentary
    expect_grounded: bool


# Grounded paraphrases only restate figures that the report actually computed.
GROUNDED = [
    EvalCase("main-paraphrase-rounded", "main", "grounded",
             "Operating profit landed at $1.14M against a $1.39M budget, unfavorable by $252.1K. "
             "Revenue was $5.85M ($183.5K under plan) and expenses $4.71M ($68.6K over plan). "
             "11 of 90 lines were material. Subscription Revenue missed by $127.0K in May (-14.0%). "
             "Cloud Hosting has been unfavorable for 4 consecutive months ($52.7K cumulative).",
             True),
    EvalCase("main-paraphrase-reordered", "main", "grounded",
             "Sales drove the drag on profit (-$180.5K) while G&A helped by $7.7K. "
             "The subscription miss ran for 2 months ($237.9K cumulative). "
             "Professional Services Revenue came in $45.0K over budget (+35.0%), favorable. "
             "Re-forecast lines whose variance repeats for 2+ months.",
             True),
    EvalCase("pvm-paraphrase", "pvm", "grounded",
             "Subscriptions revenue was $1.98M vs budget $1.97M (+$13.6K). "
             "Price -$40.1K, volume +$125.5K, mix -$71.8K. "
             "25,132 units sold vs 23,625 budget. Starter Plan was favorable for 3 months running "
             "($57.3K cumulative). Operating profit $1.79M vs $1.83M, unfavorable by $33.5K.",
             True),
    EvalCase("fy-paraphrase", "full_year", "grounded",
             "Full-year operating profit outlook is $2.12M vs budget $2.94M (-$820.5K): "
             "-$252.1K already in YTD actuals and -$568.4K from the open months. "
             "Revenue outlook $12.09M vs $12.75M; expenses $9.96M vs $9.80M. "
             "Subscription Revenue is $786.3K unfavorable for the year, running at 90.4% of plan "
             "over the last 3 months.",
             True),
]

HALLUCINATED = [
    EvalCase("main-invented-dollar", "main", "hallucinated",
             "Operating profit was $1.14M vs budget $1.39M, an unfavorable variance of $352.1K.",
             False),
    EvalCase("main-wrong-percent", "main", "hallucinated",
             "Sales Subscription Revenue (2026-05) came in $127.0K under budget (-41.0%), unfavorable.",
             False),
    EvalCase("main-transposed-digits", "main", "hallucinated",
             "Sales Subscription Revenue came in $172.0K under budget, unfavorable.",
             False),
    EvalCase("main-fabricated-streak", "main", "hallucinated",
             "Engineering Cloud Hosting: unfavorable for 6 months running ($52.7K cumulative).",
             False),
    EvalCase("pvm-invented-mix", "pvm", "hallucinated",
             "Subscriptions: Price -$40.1K, volume +$125.5K, mix -$91.8K.",
             False),
    EvalCase("fy-invented-outlook", "full_year", "hallucinated",
             "Operating profit outlook $2.52M vs full-year budget $2.94M (-$820.5K).",
             False),
]


def _load(dataset: str):
    rows = load_csv(SAMPLES[dataset])
    lines = compute_variances(rows)
    outlook = forecast_full_year(rows) if has_open_months(rows) else None
    return lines, outlook


def golden_cases() -> list[EvalCase]:
    rules = [EvalCase(f"{name}-rule", name, "rule", None, True) for name in SAMPLES]
    return rules + GROUNDED + HALLUCINATED


def run_evals() -> dict:
    """Run the golden suite and return summary metrics plus per-case results."""
    cache = {name: _load(name) for name in SAMPLES}
    cases = []
    rule_pass = rule_n = 0
    tp = fp = fn = tn = 0
    for case in golden_cases():
        lines, outlook = cache[case.dataset]
        text = case.commentary if case.commentary is not None else generate_commentary(lines, outlook=outlook)
        result = verify_grounding(text, lines, outlook=outlook)
        predicted = result.passed
        ok = predicted == case.expect_grounded
        if case.kind == "rule":
            rule_n += 1
            rule_pass += int(result.passed and not result.ungrounded_claims)
        # hallucination detection: positive class = ungrounded / hallucinated
        actual_h, pred_h = (not case.expect_grounded), (not predicted)
        if actual_h and pred_h:
            tp += 1
        elif (not actual_h) and pred_h:
            fp += 1
        elif actual_h and (not pred_h):
            fn += 1
        else:
            tn += 1
        cases.append({
            "name": case.name, "dataset": case.dataset, "kind": case.kind,
            "expect_grounded": case.expect_grounded, "passed": predicted, "ok": ok,
            "checked": len(result.checked_claims), "ungrounded": [c.raw for c in result.ungrounded_claims],
            "grounding_rate": result.grounding_rate,
        })
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    rule_rate = rule_pass / rule_n if rule_n else 1.0
    gates = rule_rate == 1.0 and f1 >= F1_GATE
    return {
        "rule_commentary_pass_rate": rule_rate,
        "precision": precision, "recall": recall, "f1": f1,
        "true_positives": tp, "false_positives": fp, "false_negatives": fn, "true_negatives": tn,
        "gates_passed": gates, "cases": cases,
    }


def _print_human(summary: dict) -> None:
    print(f"Rule-based grounding: {summary['rule_commentary_pass_rate']:.0%}")
    print(f"Hallucination detection: precision {summary['precision']:.3f}  "
          f"recall {summary['recall']:.3f}  F1 {summary['f1']:.3f}")
    print(f"Gates: {'PASS' if summary['gates_passed'] else 'FAIL'} "
          f"(need 100% rule-based grounding and F1 >= {F1_GATE})")
    for c in summary["cases"]:
        mark = "ok" if c["ok"] else "FAIL"
        extra = "" if c["passed"] else f" ungrounded={c['ungrounded']}"
        print(f"  [{mark}] {c['name']} ({c['kind']}) grounded={c['passed']} "
              f"checked={c['checked']}{extra}")


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="Numeric-grounding evals for variance commentary")
    p.add_argument("--json", action="store_true", help="print the summary as JSON")
    a = p.parse_args(argv)
    summary = run_evals()
    if a.json:
        print(json.dumps(summary, indent=2))
    else:
        _print_human(summary)
    raise SystemExit(0 if summary["gates_passed"] else 1)


if __name__ == "__main__":
    main()
