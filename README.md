# Zippto Night Owl — Are Late-Night Orders Making or Losing Money?

An enterprise-grade, end-to-end **Data Analyst & Business Intelligence project** evaluating Zippto's midnight-to-4 AM grocery delivery launch (`00:00–04:00 IST`) across four cities (`340,249` raw rows → `316,981` cleaned delivered orders).

> **Headline Finding:** Night operations lose **−₹21.52/order** (**−₹6,31,513.43** over 56 nights) vs **+₹97.17/order** during the day. Free delivery lifts night orders by **+14.85%** (`95% CI: +9.99% to +19.72%`, `p = 1.66 × 10⁻¹⁰`), but waiving the **₹25** fee caused the **control group to earn ₹2.55 L MORE pre-store margin**. **Decision: Modify** — end blanket free delivery, keep Bengaluru & Mumbai open, and consolidate Gurugram & Hyderabad (`4 → 2` night hubs/city).

---

## Technology Stack

- **Core Analysis:** Python, Pandas, NumPy, SciPy
- **SQL Engine & Parity:** SQLite (`sqlite3`) executing `sql/analysis_queries.sql` (**28/28 Python–SQL parity checks PASS**)
- **Interactive Dashboard:** Streamlit + Plotly (Dark Navy enterprise theme, 6 core pages + dedicated Official 12 Questions view)
- **Static Visualisations:** Matplotlib, Seaborn (`outputs/charts/`)
- **Testing & Quality:** `pytest` (`tests/test_analysis.py`) + Streamlit headless `AppTest`

---

## Project Structure

```text
ZIPPTO/
├── .streamlit/config.toml          # Enterprise dark navy Streamlit theme
├── data/
│   ├── orders.csv, customers.csv, stores.csv, riders.csv
│   ├── experiment_assignment.csv, cost_rider_by_hour.csv, cost_sheet.json
│   ├── questions.md, README.md
│   └── processed/                  # Cleaned CSVs + zippto.db SQLite database
├── notebooks/
│   └── zippto_analysis.ipynb       # Executed end-to-end notebook & inline charts
├── sql/
│   └── analysis_queries.sql        # All 12 official queries + breakdowns & sensitivity
├── src/
│   ├── __init__.py                 # Shared paths & official business constants
│   ├── data_cleaning.py            # Read-only cleaning pipeline & audit JSON
│   ├── analysis.py                 # Q1–Q12, SQLite loader, 28 parity checks, 95% CIs
│   └── visualizations.py           # 7 publication-grade Matplotlib/Seaborn PNGs
├── dashboard/
│   └── app.py                      # 6-page + Q1–Q12 interactive Streamlit/Plotly app
├── reports/
│   ├── executive_report.md         # Full business report with embedded charts
│   └── CFO_memo.md                 # Board-ready CFO decision memo & 30-day plan
├── outputs/
│   ├── charts/                     # 7 high-resolution PNG charts
│   ├── results/                    # JSON + CSV outputs powering dashboard
│   └── cleaned_data/               # Clean CSV exports
├── tests/
│   └── test_analysis.py            # Automated unit, integration & parity tests
├── requirements.txt
├── .gitignore
└── README.md
```

---

## Installation & Execution

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Run Analysis Pipeline & Generate Charts
```bash
python -m src.analysis
python -m src.visualizations
```

### 3. Run Automated Tests
```bash
pytest -v
```

### 4. Launch the Interactive Dashboard
```bash
python -m streamlit run dashboard/app.py
```

---

## Verified Answers — All 12 Official Questions (28/28 SQL–Python PASS)

| # | Official Question | Verified Answer | SQL |
| :---: | :--- | :--- | :---: |
| **Q1** | Delivered orders after cleaning (all 16 weeks) | **316,981** | `Q1` |
| **Q2** | Net GMV (GMV − refunds) by city since launch, ranked | **#1 Bengaluru:** ₹32,123,771.74 \| **#2 Mumbai:** ₹29,164,027.49 \| **#3 Gurugram:** ₹17,017,372.66 \| **#4 Hyderabad:** ₹16,815,852.52 | `Q2` |
| **Q3** | Night order share (%) since launch | **16.89%** (`29,343 / 173,726`) | `Q3` |
| **Q4** | Average GMV per order — Night vs Day | **Night:** ₹475.08 \| **Day:** ₹575.30 | `Q4` |
| **Q5** | On-time % (`delivered ≤ promised`) | **Night:** 80.31% \| **Day:** 66.58% | `Q5` |
| **Q6** | Contribution margin / order (incl. 896 store-nights) | **Night:** **−₹21.52** \| **Day:** **₹97.17** | `Q6` |
| **Q7** | City with most negative CM per night order | **Hyderabad** (**−₹52.14 / night order**) | `Q7` |
| **Q8** | Night repeat rate (2+ night orders since launch) | **85.72%** (`7,687 / 8,968` customers) | `Q8` |
| **Q9** | Refund rate (refunded GMV % of GMV) | **Night:** 2.72% \| **Day:** 1.81% | `Q9` |
| **Q10** | Duplicate order rows removed (by `order_id`) | **3,702** (`3,477` delivered, `123` refunded, `102` cancelled) | `Q10` |
| **Q11** | Raw rows stamped in UTC | **102,224** (`30.04%`) | `Q11` |
| **Q12** | Experiment: night orders/user & % lift | **Free delivery:** `0.7467` \| **Control:** `0.6501` \| **Lift: +14.85%** (`95% CI: +9.99% to +19.72%`) | `Q12` |

---

## Reports & Dashboard Screenshots

- **CFO Decision Memo:** [reports/CFO_memo.md](reports/CFO_memo.md)
- **Full Executive Report:** [reports/executive_report.md](reports/executive_report.md)

| Hourly Demand vs Rider Cost | Night Margin Waterfall & City Loss |
| :---: | :---: |
| ![Hourly Orders](outputs/charts/02_orders_by_hour_ist.png) | ![CM Waterfall and Cities](outputs/charts/04_cm_waterfall_and_cities.png) |

| Refund Sensitivity | Weekly Night Trend & Repeat Distribution |
| :---: | :---: |
| ![Refund Sensitivity](outputs/charts/05_refund_sensitivity.png) | ![Weekly Trend and Repeat](outputs/charts/07_weekly_night_trend_and_repeat.png) |

---

## GitHub Publication Instructions

```bash
git init
git add .
git status   # Confirm raw/customer-level CSVs & .db are ignored by .gitignore
git commit -m "Zippto Night Owl: verified Python/SQL analytics, dashboard & CFO memo"
git branch -M main
git remote add origin https://github.com/<your-username>/zippto-night-owl.git
git push -u origin main
```

---

## Streamlit Community Cloud Deployment

The dashboard runs directly from the **lightweight, non-PII aggregated CSVs & JSON committed inside `outputs/results/`** (`daily_city_daypart.csv`, `daily_store_nights.csv`, `city_hour_daypart.csv`, `hypothetical_fee_scenario_by_city.csv`, and all Q1–Q12 summary tables). **Zero raw or customer-level CSVs are required or exposed on GitHub or Streamlit Cloud.**

1. Go to [share.streamlit.io](https://share.streamlit.io) and connect `https://github.com/SAISINDHU2/zippto-night-owl`.
2. Set **Branch:** `main` and **Main file path:** `dashboard/app.py`.
3. Click **Deploy** — Streamlit Cloud automatically installs `requirements.txt` and applies `.streamlit/config.toml`.

*(To regenerate `outputs/results/` from the raw dataset locally, place the official v1.1 CSVs in `data/` and run `python -m src.analysis`.)*

---

## Limitations

- Original raw CSVs and customer-level exports are excluded via `.gitignore` for privacy and repo size.
- Cross-daypart retention (`Both Day & Night` users spending `₹3,846.84` vs `₹2,283.59` day-only) is observational; it does not isolate causal daytime halo effects.
- No SKU-level margin or marketing acquisition spend data is included in this dataset.
