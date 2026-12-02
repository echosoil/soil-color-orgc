#!/usr/bin/env python3
# Must be run from the project root.

import argparse
import importlib.util
from pathlib import Path


script = Path("scripts/compare_orgC_lab_vs_CS.py")

spec = importlib.util.spec_from_file_location(
    "compare_orgC",
    script,
)

if spec is None or spec.loader is None:
    raise RuntimeError(
        f"Could not load comparison script: {script}"
    )

compare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare)

compare.INPUT_XLSX = (
    "outputs/test_stat_orgC_enriched_combined.xlsx"
)

compare.OUTPUT_DIR = (
    "outputs/orgC_comparison_outputs/"
    "01_citizen_lab_vs_orgC_CS"
)

compare.LAB_COL = "orgC_lab"
compare.CS_COL = "orgC_CS"
compare.ID_COL = "ID"

parser = argparse.ArgumentParser(description="Compare stored citizen values to laboratory SOC")
parser.add_argument("--citizen-quantity", choices=["SOC", "SOM"], required=True)
parser.add_argument("--som-factor", type=float, default=1.724)
args = parser.parse_args()
compare.CS_QUANTITY = args.citizen_quantity
compare.SOM_FACTOR = args.som_factor
compare.main()