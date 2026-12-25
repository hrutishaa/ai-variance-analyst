"""AI Variance Analyst: budget-vs-actual variance analysis with plain-English commentary."""
from .core import VarianceLine, load_csv, compute_variances, summarize, rollup
from .commentary import generate_commentary
from .excel import build_report, export_excel, xlsx_bytes
from .forecast import ForecastLine, Outlook, forecast_full_year
from .grounding import (FactSet, GroundingResult, NumericClaim, collect_facts, extract_claims,
                        format_grounding, verify_grounding)
from .pvm import PVMGroup, ProductPVM, decompose_pvm
from .runrate import VariancePattern, detect_run_rate, run_lengths

__all__ = ["VarianceLine", "load_csv", "compute_variances", "summarize", "rollup", "generate_commentary",
           "VariancePattern", "detect_run_rate", "run_lengths",
           "PVMGroup", "ProductPVM", "decompose_pvm",
           "ForecastLine", "Outlook", "forecast_full_year",
           "build_report", "export_excel", "xlsx_bytes",
           "NumericClaim", "FactSet", "GroundingResult", "extract_claims", "collect_facts",
           "verify_grounding", "format_grounding"]
__version__ = "0.5.1"
