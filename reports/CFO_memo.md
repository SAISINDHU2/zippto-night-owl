# CFO DECISION MEMORANDUM

**TO:** Chief Financial Officer, Zippto  
**FROM:** Data Analytics & Business Intelligence Team  
**DATE:** 26 December 2026  
**SUBJECT:** Profitability Review & Strategic Decision — *Zippto Night Owl* (`00:00–04:00 IST`)

---

## 1. Executive Summary

Zippto's midnight-to-4 AM delivery program (**Night Owl**) has completed its first **8 weeks** (`28 Sep – 22 Nov 2026 IST`, 56 nights) across 16 night-enabled dark stores in four cities. After rigorous data cleaning (`340,249` raw rows → `316,981` delivered orders, **28/28 SQL–Python parity checks PASS**), the evidence supports a clear decision:

> **FINAL DECISION: MODIFY NIGHT DELIVERY — Do NOT shut it down completely, and STOP blanket free night delivery immediately.**

- **Headline Profitability:** Night orders generated **`−₹6,31,513.43`** (**`−₹21.52/order`**) vs **`+₹1,40,30,313.76`** (**`+₹97.17/order`**) for daytime orders.
- **Root Causes:** (1) Waiving the **₹25** delivery fee destroyed **₹24.73/order** in pre-store margin, and (2) **Gurugram and Hyderabad** operate at half the required order density, accounting for **83.8%** (`−₹5,29,276.12`) of total night losses.
- **Customer Demand Is Real:** Night orders represent **16.89%** of post-launch volume (`29,343` orders), **85.72%** of night customers repeat, and **20.6%** of active customers (`7,740`) order across both day and night windows (`₹3,846.84` GMV/customer vs `₹2,283.59` day-only).

---

## 2. Business Problem

The CFO raised concerns that late-night operations lose money due to elevated rider pay (`₹58/order`) and fixed nightly dark-store staffing (`₹2,300/store-night`). The Growth team argued that night delivery drives engagement and retention, supported by a 50/50 randomized free-delivery experiment (`42,000` users). This memo reconciles both perspectives using verified unit economics.

---

## 3. Dataset Overview

| Source File | Rows | Purpose |
| :--- | :---: | :--- |
| `orders.csv` | 340,249 | 16 weeks of raw order events (`app` + `legacy_pos`) |
| `customers.csv` | 42,000 | Customer city & signup date (`2025-06-30` to `2026-08-03`) |
| `experiment_assignment.csv` | 42,000 | 50/50 assignment: `free_delivery` (`21,098`) vs `control` (`20,902`) |
| `stores.csv` | 28 | 7 stores/city (`4` night-enabled, `3` day-only) = **16 night-enabled** |
| `riders.csv` | 240 | 60 riders/city |
| `cost_rider_by_hour.csv` | 24 | ₹58 (`00–03`), ₹42 (`04–05`, `22–23`), ₹34 (`06–21`) |
| `cost_sheet.json` | — | 22% gross margin on `(GMV − discount)`, ₹7 packaging/order, ₹2,300/store-night |

---

## 4. Methodology

- Reproducible pipeline implemented in Python (`src/data_cleaning.py`, `src/analysis.py`) and cross-validated in SQLite (`sql/analysis_queries.sql`).
- Official definitions: **Night** = `00:00–04:00 IST` (hours `0, 1, 2, 3`); **Day** = all other hours; **Since launch** = `>= 2026-09-28 00:00:00 IST` (`28 Sep – 22 Nov 2026`, 56 nights).
- Official cost-sheet formula:
  - `Net Revenue = 0.22 × (GMV − Discount) + Delivery Fee`
  - `Contribution Margin = Net Revenue − Rider Cost − ₹7.00 − Allocated Night Store Cost`
- All **896 store-nights** (`16` night-enabled stores × `56` nights = `₹20,60,800.00`) are charged in full. Zero store-nights had zero orders (`min = 10`, `max = 66` orders/store-night).

---

## 5. Data-Cleaning Decisions

Full audit logged in [data_quality_report.md](data_quality_report.md):
- **Deduplicated by `order_id`:** Removed **`3,702`** duplicate rows (`1,133` exact copies + `2,569` cross-system / spelling duplicates; **0** conflicts after normalization).
- **Excluded test orders:** Removed **`900`** deduplicated test rows (`is_test = True`, `customer_id = 'C_TEST_QA'`).
- **Converted UTC → IST (+05:30):** Fixed **`102,224`** raw `legacy_pos` rows (`30.04%`, matching ISO-8601 `'Z'` suffix 1:1).
- **Normalized city spellings:** Mapped **13 raw variants** (whitespace, case, old names, abbreviations) to 4 canonical cities with **0** mismatches against `stores.csv` and `riders.csv`.
- **Linked refunds via `base_order_id` (`-R` stripped):** Every `REFUNDED` row is stamped **+6 hours after** the original order; linking prevented **`4,303`** refunds from shifting across the night/day boundary and **`33`** from shifting across the launch boundary.
- **Delivered-order filter:** Excluded `8,661` cancelled rows and separated `10,005` refund rows (re-attached as `refund_amount`), yielding **`316,981` cleaned delivered orders** across 16 weeks (**`173,726`** post-launch).

---

## 6. Night vs. Day Performance

| Metric (Post-Launch, 28 Sep – 22 Nov 2026) | Night (00:00–04:00 IST) | Day (04:00–24:00 IST) | Delta |
| :--- | :---: | :---: | :---: |
| Delivered orders | **29,343** (`16.89%`) | **144,383** (`83.11%`) | — |
| Average Order Value (GMV) | **₹475.08** | **₹575.30** | −₹100.22 (−17.4%) |
| On-Time Delivery % | **80.31%** (15 min SLA) | **66.58%** (10 min SLA) | +13.73 pp |
| Refund Rate (% of GMV) | **2.72%** | **1.81%** | +0.91 pp |
| Repeat Rate (2+ orders) | **85.72%** | **80.20%** | +5.52 pp |
| Contribution Margin / Order | **−₹21.52** | **+₹97.17** | −₹118.69 |

*Weekly night volume eased from **3,946 orders in Week 9** (`−₹18.96/order`) to **3,538 orders in Week 16** (`−₹22.73/order`), showing demand is not ramping up toward break-even on its own.*

---

## 7. Contribution Margin Analysis

| P&L Component (Post-Launch, 56 Nights) | Night (29,343 Orders) | Day (144,383 Orders) |
| :--- | :---: | :---: |
| Net Revenue | ₹33,36,581.57 (`₹113.71/ord`) | ₹2,00,67,264.76 (`₹138.99/ord`) |
| Rider Cost (`₹58` night vs `₹34–42` day) | ₹17,01,894.00 (`₹58.00/ord`) | ₹50,26,270.00 (`₹34.81/ord`) |
| Packaging Cost (`₹7/ord`) | ₹2,05,401.00 (`₹7.00/ord`) | ₹10,10,681.00 (`₹7.00/ord`) |
| **Pre-Store Contribution Margin** | **₹14,29,286.57 (`₹48.71/ord`)** | **₹1,40,30,313.76 (`₹97.17/ord`)** |
| Fixed Night Store Cost (`896 × ₹2,300`) | ₹20,60,800.00 (`₹70.23/ord`) | ₹0.00 |
| **Headline Contribution Margin** | **−₹6,31,513.43 (`−₹21.52/ord`)** | **+₹1,40,30,313.76 (`+₹97.17/ord`)** |

*Every night hour (`00:00–03:59 IST`) loses `−₹20.99` to `−₹22.04/order` once fixed store cost is allocated, whereas every operating daytime hour (`06:00–23:59 IST`) earns `+₹89.63` to `+₹99.32/order`. Zippto has no delivered orders between `04:00` and `05:59 IST`.*

---

## 8. City-Level Findings

| City | Net GMV Rank (Day+Night) | Night Orders | Avg Ord / Store-Night | Overall CM (Day+Night) | Night-Only Total CM | Night CM / Order |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bengaluru** | #1 (₹3.21 Cr) | 10,070 | **44.96** | ₹47,03,279.64 | −₹17,815.72 | **−₹1.77** |
| **Mumbai** | #2 (₹2.92 Cr) | 8,973 | **40.06** | ₹42,24,145.68 | −₹84,421.58 | **−₹9.41** |
| **Gurugram** | #3 (₹1.70 Cr) | 5,239 | 23.39 | ₹22,50,422.17 | −₹2,65,379.95 | **−₹50.65** |
| **Hyderabad** | #4 (₹1.68 Cr) | 5,061 | 22.59 | ₹22,20,952.83 | −₹2,63,896.17 | **−₹52.14** |

- **15 of 16 night-enabled stores** lose money today; only **`SBEN01` (Bengaluru)** is profitable (**+₹0.25/order**, `+₹636.62` total at `46.21` ord/store-night).
- **Gurugram + Hyderabad drive 83.8%** (`−₹5,29,276.12`) of total night losses.

---

## 9. Customer Retention Findings

Out of **`37,580`** active post-launch customers (`40,334` across all 16 weeks):
- **Both Day & Night (`7,740` | 20.6%):** `7.26` avg orders (`3.27` night, `3.98` day), **`₹3,846.84` GMV/customer**
- **Day Only (`28,612` | 76.1%):** `3.97` avg orders, **`₹2,283.59` GMV/customer**
- **Night Only (`1,228` | 3.3%):** `3.27` avg orders, **`₹1,540.12` GMV/customer**
- **Q8 Night Repeat Rate:** **`85.72%`** (`7,687 / 8,968` night customers placed 2+ night orders; `62.8%` placed 3+ orders). *(Cross-check over all `42,000` assigned users: `18.30%`.)*

---

## 10. Experiment Findings (`free_delivery` vs. `control`)

| Group | Assigned Users | Night Orders | Conv. % | Orders / User | Avg Fee | Avg Pre-Store CM | Total Pre-Store CM |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `free_delivery` | 21,098 | 15,754 | 21.53% | **0.7467** | ₹0.00 | **₹37.26** | ₹5,86,968.58 |
| `control` | 20,902 | 13,589 | 21.17% | **0.6501** | ₹25.00 | **₹61.99** | ₹8,42,317.99 |

- **Demand lift:** `+0.0966 orders/user` (`95% CI: +0.0670 to +0.1262`), relative lift **`+14.85%`** (`95% CI: +9.99% to +19.72%`, Welch `t = 6.39`, `p = 1.66 × 10⁻¹⁰`).
- **Margin impact:** AOV barely moved (`₹475.54` vs `₹474.54`), and refund rates were unchanged (`2.70%` vs `2.73%`). Waiving ₹25 cut pre-store margin by **39.9%** — so **`control` earned ₹2,55,349 MORE pre-store contribution** than `free_delivery`.

---

## 11. Refund Analysis & Sensitivity (Separate from Official Headline)

Night refund rate (**`2.72%`**, `₹3,78,998.28` across `1,357` refunded night orders) runs **+0.91 pp** above daytime (**`1.81%`**, `₹15,03,782.75`). Only `66 / 10,005` total refunds are full refunds; `9,939` are partial.

| Scenario | Night Total CM | Night CM / Order | Day CM / Order |
| :--- | :---: | :---: | :---: |
| **Headline (official cost sheet)** | **−₹6,31,513.43** | **−₹21.52** | +₹97.17 |
| Adjusted: less 22% of refunded GMV | −₹7,14,893.05 | −₹24.36 | +₹94.88 |
| Adjusted: less 100% of refunded GMV | −₹10,10,511.71 | −₹34.44 | +₹86.76 |

---

## 12. Risks & Limitations

- **Observational halo bias:** Higher spend by `Both Day & Night` users (`₹3,846.84`) may reflect self-selection by power users rather than causal retention lift from night availability.
- **No SKU-level margins:** Cannot diagnose which item categories drive the `2.72%` night refund rate or optimize product mix.
- **8-week launch window:** Post-subsidy churn after restoring the ₹25 delivery fee is unobserved and should be monitored.

---

## 13. Break-Even & Hypothetical ₹25 Delivery-Fee Analysis

> **Clearly labeled hypothetical scenario — NOT actual headline results.**

- **Current mixed delivery fee (`₹48.71` pre-store CM):** Break-even = **`47.22` orders/store-night**.
- **Hypothetical all-₹25 delivery fee (`₹62.13` pre-store CM; control actual `₹61.99`):** Break-even = **`37.02–37.11` orders/store-night**.

| City | Constant-Volume CM (₹) | Viable (Const. Vol.) | Control-Rate Ord/sn | Volume-Adjusted CM (₹) | Viable (Vol.-Adj.) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Bengaluru** | +₹1,15,659 | Yes | 42.64 | **+₹75,430** | **Yes** |
| **Mumbai** | +₹38,228 | Yes | 36.70 | **−₹6,086** | **Borderline** |
| **Gurugram** | −₹1,94,030 | No | 21.10 | −₹2,26,502 | No |
| **Hyderabad** | −₹1,97,521 | No | 21.47 | −₹2,10,871 | No |
| **Network Total** | **−₹2,37,663** | — | **30.47** | **−₹3,68,266** | — |

---

## 14. Business Recommendations

1. **Continue night delivery selectively — do NOT exit overnight entirely** (retain high-value repeat customers and Bengaluru viability).
2. **Restore the ₹25 night delivery fee immediately** (Week 1) and test a **₹750+ minimum-order-value (MOV) waiver** so higher basket margins fund free delivery.
3. **Keep Bengaluru & Mumbai active (8 stores)** — Bengaluru clears break-even even at lower control demand; Mumbai sits within `0.4 ord/sn` of break-even.
4. **Consolidate Gurugram & Hyderabad night hubs (`4 → 2` stores/city, Weeks 2–4)** — cuts fixed store costs by **`₹5,15,200`** per 8 weeks while keeping repeat coverage active. Gate continuation on `≥38 orders/hub-night`.
5. **Target night refund leakage (`2.72% → 1.81%`)** via late-shift picking audits and cold-chain checks (~`₹1.26 L` GMV recovery per 8 weeks).
6. **Fix upstream data ingestion** — enforce IST timezone standardization on `legacy_pos`, ingest-time `order_id` deduplication, and canonical city IDs.

---

## 15. Final Decision

**MODIFY.** Restore the **₹25 night delivery fee**, keep **Bengaluru** and **Mumbai** running (tracking Mumbai closely at its `37.1` ord/sn break-even), consolidate **Gurugram** and **Hyderabad** from 4 to 2 night hubs to eliminate fixed-cost drag, and track post-change retention and refund rates over the next 30 days before making any further expansion decisions.
