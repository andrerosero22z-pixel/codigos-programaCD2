from __future__ import annotations
import os
from dataclasses import dataclass

SEED = 42

@dataclass(frozen=True)
class Paths:
    BASE_DIR: str
    DATA_DIR: str
    RAW_DIR: str
    TABLE_DIR: str
    REPORTS_DIR: str
    FIG_DIR: str

def get_paths() -> Paths:
    base = os.path.dirname(os.path.abspath(__file__))
    data = os.path.join(base, "data")
    raw = os.path.join(data, "raw")
    tables = os.path.join(data, "tables_csv")
    reports = os.path.join(base, "reports")
    figs = os.path.join(reports, "figures")
    return Paths(
        BASE_DIR=base,
        DATA_DIR=data,
        RAW_DIR=raw,
        TABLE_DIR=tables,
        REPORTS_DIR=reports,
        FIG_DIR=figs,
    )

RAW_DATASET_NAME = "restaurant_orders.csv"
