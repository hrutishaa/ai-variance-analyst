"""AI Variance Analyst: budget-vs-actual variance analysis with plain-English commentary."""
from .core import VarianceLine, load_csv, compute_variances, summarize, rollup
from .commentary import generate_commentary
from .excel import build_report, export_excel, xlsx_bytes
from .forecast import ForecastLine, Outlook, forecast_full_year
from .pvm import PVMGroup, ProductPVM, decompose_pvm
from .waterfall import build_waterfall, export_waterfall, waterfall_svg
from .runrate import VariancePattern, detect_run_rate, run_lengths

__all__ = ["VarianceLine", "load_csv", "compute_variances", "summarize", "rollup", "generate_commentary",
           "VariancePattern", "detect_run_rate", "run_lengths",
           "PVMGroup", "ProductPVM", "decompose_pvm",
           "build_waterfall", "export_waterfall", "waterfall_svg",
           "ForecastLine", "Outlook", "forecast_full_year",
           "build_report", "export_excel", "xlsx_bytes"]
__version__ = "0.5.0"
