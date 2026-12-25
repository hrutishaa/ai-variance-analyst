import json
import shutil
import subprocess
from pathlib import Path

import pytest

from variance_analyst import (collect_facts, compute_variances, extract_claims, forecast_full_year,
                              generate_commentary, load_csv, verify_grounding)
from variance_analyst.cli import main
from variance_analyst.evals import run_evals
from variance_analyst.grounding import format_grounding
from variance_analyst.pvm import decompose_pvm
from variance_analyst.runrate import detect_run_rate

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "data" / "sample_budget_vs_actuals.csv"
PVM = ROOT / "data" / "sample_revenue_pvm.csv"
FY = ROOT / "data" / "sample_full_year.csv"
HDR = "month,department,account,account_type,budget,actual\n"


def lines(body):
    return compute_variances(load_csv(HDR + body))


def test_extract_currency_percent_units_and_streaks():
    text = ("Profit $1.2M vs $1,234,567, variance -$45.2K (+12.4%, -8.0%, 100%). "
            "2,400 units sold vs 2,700 budget. 3 consecutive months, 4-month streak, 2+ months. "
            "11 of 90 lines.")
    claims = extract_claims(text)
    kinds = {(c.raw, c.kind) for c in claims}
    assert ("$1.2M", "currency") in kinds
    assert ("$1,234,567", "currency") in kinds
    assert ("-$45.2K", "currency") in kinds
    assert ("+12.4%", "percent") in kinds and ("-8.0%", "percent") in kinds and ("100%", "percent") in kinds
    assert ("2,400", "count") in kinds and ("2,700", "count") in kinds
    assert ("3", "count") in kinds and ("4", "count") in kinds and ("2", "count") in kinds
    assert ("11", "count") in kinds and ("90", "count") in kinds


def test_extract_ignores_dates_quarters_and_list_markers():
    text = "1. In 2026-01 (Q1, FY2026) profit was $1.14M.\n2. Watch next month."
    claims = extract_claims(text)
    assert [c.raw for c in claims] == ["$1.14M"]


def test_rounding_tolerance_matches_display_precision():
    ls = lines("2026-01,S,Rev,revenue,1000000,1234567\n")
    assert verify_grounding("$1,234,567", ls).passed
    assert verify_grounding("$1.23M", ls).passed
    assert verify_grounding("$1.2M", ls).passed
    assert not verify_grounding("$1.234M", ls).passed
    assert not verify_grounding("$1.3M", ls).passed


def test_sign_and_favorable_unfavorable_wording():
    ls = lines("2026-01,E,Cloud,expense,100000,145200\n")
    assert verify_grounding("-$45.2K", ls).passed
    assert verify_grounding("$45.2K unfavorable", ls).passed
    result = verify_grounding("Cloud was -$45.2K vs plan.", ls)
    assert result.passed and result.checked_claims[0].kind == "currency"
    assert result.checked_claims[0].start == 10


def test_percent_ratio_matches_displayed_percent():
    ls = lines("2026-01,S,Rev,revenue,1000,1124\n")
    assert ls[0].variance_pct == pytest.approx(0.124)
    assert verify_grounding("Revenue was +12.4% vs plan.", ls).passed
    assert not verify_grounding("Revenue was +18.4% vs plan.", ls).passed


def test_pvm_and_outlook_facts_are_allowed():
    pvm_lines = compute_variances(load_csv(PVM))
    groups = decompose_pvm(pvm_lines)
    mix = next(g.mix_effect for g in groups if g.department == "Subscriptions")
    text = generate_commentary(pvm_lines)
    assert "mix" in text
    assert verify_grounding(text, pvm_lines).passed
    facts = collect_facts(pvm_lines)
    assert any(abs(f - mix) < 1e-6 for f in facts.currency)
    assert 25132.0 in facts.count
    assert not verify_grounding("mix -$91.8K", pvm_lines).passed

    rows = load_csv(FY)
    fy_lines = compute_variances(rows)
    outlook = forecast_full_year(rows)
    fy_text = generate_commentary(fy_lines, outlook=outlook)
    result = verify_grounding(fy_text, fy_lines, outlook=outlook)
    assert result.passed and result.grounding_rate == 1.0
    assert verify_grounding("outlook $2.12M running at 90.4% of plan over the last 3 months",
                            fy_lines, outlook=outlook).passed
    assert not verify_grounding("outlook $2.52M", fy_lines, outlook=outlook).passed


def test_rule_commentary_is_grounded_on_all_samples():
    for path in (MAIN, PVM, FY):
        rows = load_csv(path)
        ls = compute_variances(rows)
        outlook = forecast_full_year(rows) if any(r["actual"] is None for r in rows) else None
        result = verify_grounding(generate_commentary(ls, outlook=outlook), ls, outlook=outlook)
        assert result.passed, (path.name, [c.raw for c in result.ungrounded_claims])
        assert result.ungrounded_claims == ()
        assert format_grounding(result).startswith("Grounded:")


def test_cli_check_grounding_and_default_output_unchanged(capsys):
    main([str(MAIN)])
    plain = capsys.readouterr()
    assert "Operating profit" in plain.out
    assert "Grounded:" not in plain.out and "Grounded:" not in plain.err
    main([str(MAIN), "--check-grounding"])
    checked = capsys.readouterr()
    assert checked.out == plain.out
    assert "Grounded:" in checked.err
    assert "numbers verified" in checked.err


def test_cli_check_grounding_fails_on_ungrounded_llm_text(monkeypatch, capsys):
    monkeypatch.setattr("variance_analyst.cli.generate_commentary",
                        lambda *a, **k: "Operating profit missed by $999.9K.")
    with pytest.raises(SystemExit) as exc:
        main([str(MAIN), "--check-grounding"])
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "Ungrounded" in err and "$999.9K" in err


def test_eval_harness_metrics_and_gates():
    summary = run_evals()
    assert summary["rule_commentary_pass_rate"] == 1.0
    assert summary["f1"] >= 0.95
    assert summary["gates_passed"]
    assert summary["precision"] == 1.0 and summary["recall"] == 1.0
    kinds = {c["kind"] for c in summary["cases"]}
    assert kinds == {"rule", "grounded", "hallucinated"}
    assert all(c["ok"] for c in summary["cases"])


def test_evals_cli_json(capsys):
    from variance_analyst.evals import main as evals_main
    with pytest.raises(SystemExit) as exc:
        evals_main(["--json"])
    assert exc.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["gates_passed"] and payload["rule_commentary_pass_rate"] == 1.0


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.parametrize("sample", [MAIN, PVM, FY], ids=["main", "pvm", "full-year"])
def test_web_demo_js_matches_python(tmp_path, sample):
    rows = load_csv(sample)
    ls = compute_variances(rows)
    outlook = forecast_full_year(rows) if any(r["actual"] is None for r in rows) else None
    text = generate_commentary(ls, outlook=outlook)
    report = {
        "text": text,
        "lines": [l.to_dict() for l in ls],
        "patterns": [p.to_dict() for p in detect_run_rate(ls)],
        "pvm": [g.to_dict() for g in decompose_pvm(ls)],
        "outlook": None if outlook is None else outlook.to_dict(),
        "runRateMonths": 2,
    }
    data = tmp_path / "report.json"
    data.write_text(json.dumps(report))
    js = json.loads(subprocess.run(["node", str(ROOT / "tests" / "grounding_parity.js"), str(data)],
                                   capture_output=True, text=True, check=True).stdout)
    py = verify_grounding(text, ls, outlook=outlook)
    assert js["result"]["passed"] is True
    assert [c["raw"] for c in js["result"]["checked_claims"]] == [c.raw for c in py.checked_claims]
    assert [c["kind"] for c in js["result"]["checked_claims"]] == [c.kind for c in py.checked_claims]
    facts = collect_facts(ls, outlook=outlook)
    assert len(js["facts"]["currency"]) == len(facts.currency)
    assert len(js["facts"]["count"]) == len(facts.count)

    hall = text.replace("$1.14M", "$9.99M").replace("$1.79M", "$9.99M")
    if hall == text:
        hall = text + " Invented miss of $9.99M."
    report["text"] = hall
    data.write_text(json.dumps(report))
    js_h = json.loads(subprocess.run(["node", str(ROOT / "tests" / "grounding_parity.js"), str(data)],
                                     capture_output=True, text=True, check=True).stdout)
    py_h = verify_grounding(hall, ls, outlook=outlook)
    assert js_h["result"]["passed"] is False and py_h.passed is False
    assert [c["raw"] for c in js_h["result"]["ungrounded_claims"]] == [c.raw for c in py_h.ungrounded_claims]
