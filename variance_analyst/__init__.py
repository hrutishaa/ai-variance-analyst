"""AI Variance Analyst: budget-vs-actual variance analysis with plain-English commentary."""
from .core import VarianceLine, load_csv, compute_variances, summarize, rollup
from .commentary import generate_commentary
from .excel import build_report, export_excel, xlsx_bytes
from .pptx import build_pptx_bytes, export_pptx
from .forecast import ForecastLine, Outlook, forecast_full_year
from .pvm import PVMGroup, ProductPVM, decompose_pvm
from .runrate import VariancePattern, detect_run_rate, run_lengths

__all__ = ["VarianceLine", "load_csv", "compute_variances", "summarize", "rollup", "generate_commentary",
           "VariancePattern", "detect_run_rate", "run_lengths",
           "PVMGroup", "ProductPVM", "decompose_pvm",
           "ForecastLine", "Outlook", "forecast_full_year",
           "build_report", "export_excel", "xlsx_bytes",
           "build_pptx_bytes", "export_pptx"]
__version__ = "0.6.0"
