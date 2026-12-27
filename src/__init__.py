"""Zippto Night Owl analysis package.

Shared paths and official business-definition constants used consistently
across data cleaning, analysis, SQLite validation, visualisations, tests,
and the Streamlit dashboard.
"""

from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
PROCESSED_DIR = DATA_DIR / "processed"
CLEANED_OUTPUT_DIR = OUTPUTS_CLEANED_DIR = ROOT_DIR / "outputs" / "cleaned_data"
RESULTS_DIR = ROOT_DIR / "outputs" / "results"
CHARTS_DIR = ROOT_DIR / "outputs" / "charts"
SQL_PATH = ROOT_DIR / "sql" / "analysis_queries.sql"
DB_PATH = PROCESSED_DIR / "zippto.db"

# Official business definitions (from data/questions.md)
LAUNCH_TS_IST = pd.Timestamp("2026-09-28 00:00:00")
NIGHT_HOURS = (0, 1, 2, 3)

CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}
CANONICAL_CITIES = ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad")
