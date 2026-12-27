# Zippto Night Owl — Automated Validation Report

Generated programmatically from `outputs/results/sql_python_parity.csv` and `outputs/results/analysis_summary.json`.

## Python vs. SQLite Parity Summary: **28 / 28 PASS**

| Metric / Check | Python Value | SQLite Value | Abs Diff | Status |
| :--- | :---: | :---: | :---: | :---: |
| Q1: Cleaned delivered orders | 316,981.0000 | 316,981.0000 | 0.000000 | **PASS** |
| Q2: Net GMV (Bengaluru) | 32,123,771.7400 | 32,123,771.7400 | 0.000000 | **PASS** |
| Q2: Net GMV (Mumbai) | 29,164,027.4900 | 29,164,027.4900 | 0.000000 | **PASS** |
| Q2: Net GMV (Gurugram) | 17,017,372.6600 | 17,017,372.6600 | 0.000000 | **PASS** |
| Q2: Net GMV (Hyderabad) | 16,815,852.5200 | 16,815,852.5200 | 0.000000 | **PASS** |
| Q3: Night order share (%) | 16.8904 | 16.8904 | 0.000009 | **PASS** |
| Q4: AOV (Night) | 475.0760 | 475.0800 | 0.004028 | **PASS** |
| Q5: On-time % (Night) | 80.3122 | 80.3122 | 0.000030 | **PASS** |
| Q6: CM/order (Night) | -21.5218 | -21.5200 | 0.001775 | **PASS** |
| Q9: Refund rate % (Night) | 2.7188 | 2.7188 | 0.000048 | **PASS** |
| Q4: AOV (Day) | 575.3008 | 575.3000 | 0.000771 | **PASS** |
| Q5: On-time % (Day) | 66.5840 | 66.5840 | 0.000016 | **PASS** |
| Q6: CM/order (Day) | 97.1743 | 97.1700 | 0.004278 | **PASS** |
| Q9: Refund rate % (Day) | 1.8104 | 1.8104 | 0.000002 | **PASS** |
| Q7: Night CM/order (Hyderabad) | -52.1431 | -52.1400 | 0.003089 | **PASS** |
| Q7: Night CM/order (Gurugram) | -50.6547 | -50.6500 | 0.004696 | **PASS** |
| Q7: Night CM/order (Mumbai) | -9.4084 | -9.4100 | 0.001599 | **PASS** |
| Q7: Night CM/order (Bengaluru) | -1.7692 | -1.7700 | 0.000812 | **PASS** |
| Q8: Night repeat rate (%) | 85.7159 | 85.7159 | 0.000021 | **PASS** |
| Q10: Duplicate rows removed | 3,702.0000 | 3,702.0000 | 0.000000 | **PASS** |
| Q11: Raw UTC rows | 102,224.0000 | 102,224.0000 | 0.000000 | **PASS** |
| Q12: Orders/user (free_delivery) | 0.7467 | 0.7467 | 0.000000 | **PASS** |
| Q12: Orders/user (control) | 0.6501 | 0.6501 | 0.000000 | **PASS** |
| Q12: % Lift vs control | 14.8550 | 14.8550 | 0.000002 | **PASS** |
| SENS: CM-22% refund (Night) | -24.3633 | -24.3600 | 0.003325 | **PASS** |
| SENS: CM-100% refund (Night) | -34.4379 | -34.4400 | 0.002086 | **PASS** |
| SENS: CM-22% refund (Day) | 94.8829 | 94.8800 | 0.002926 | **PASS** |
| SENS: CM-100% refund (Day) | 86.7590 | 86.7600 | 0.000956 | **PASS** |

## Headline Business Checks

| Check | Expected Definition | Verified Value |
| :--- | :--- | :--- |
| Q1 Cleaned delivered orders (16 wks) | Non-test, deduplicated `DELIVERED` | `316,981` |
| Post-launch delivered orders | `>= 2026-09-28 00:00:00 IST` | `173,726` |
| Night / Day CM per order | Exact `cost_sheet.json`, 896 store-nights | Night `₹-21.52` / Day `₹97.17` |
| Total night contribution margin | 56 nights × 16 stores × ₹2,300 fixed cost | `₹-631,513.43` |
| Q12 Experiment % lift (95% CI) | All `42,000` assigned users | `+14.86%` (`+9.99%` to `+19.72%`, `p = 1.66e-10`) |

*Also verified separately via `python -m pytest -v` (12/12 tests) and headless Streamlit `AppTest` (7/7 pages + locked Q1–Q12 under active filters).*
