# Zippto Night Owl — Executive Analysis Report

**Subtitle:** Are Late-Night Orders (`00:00–04:00 IST`) Making or Losing Money?  
**Analysis Window:** 16 weeks (`3 Aug – 22 Nov 2026 IST`); post-launch period = 8 weeks (`28 Sep – 22 Nov 2026 IST`, **56 nights**)  
**Validation:** **28/28 automated Python vs. SQLite parity checks PASSED**

---

## 1. Executive Summary

Zippto's CFO hypothesized that late-night grocery delivery is losing money, while Growth highlighted strong customer demand and retention. **Both teams are partially right — but on current unit economics, the CFO's warning dominates:**

- **Night delivery is currently losing money overall:** Across `29,343` post-launch night orders, total net revenue is **₹33,36,581.57** against total operating costs of **₹39,68,095.00** (rider ₹17,01,894 + packaging ₹2,05,401 + fixed store cost ₹20,60,800), producing a **total night loss of −₹6,31,513.43 (−₹21.52 per order)**. By contrast, daytime orders earn **+₹97.17 per order** (**+₹1,40,30,313.76** total).
- **Strong repeat demand exists:** Night orders represent **16.89%** of post-launch volume, **85.72%** of night customers (`7,687 / 8,968`) placed 2+ night orders, and on-time performance is higher at night (**80.31%** vs **66.58%** day, aided by a 15-minute night promise vs 10 minutes during the day).
- **Free delivery boosts volume (+14.85%) but destroys margin:** Users in the `free_delivery` arm ordered **+14.85%** more often (`0.7467` vs `0.6501` night orders/user, `p = 1.66 × 10⁻¹⁰`). However, waiving the **₹25** delivery fee dropped pre-store margin from **₹61.99/order** (control) to **₹37.26/order** (free delivery). Consequently, the **control group generated ₹2,55,349 MORE pre-store contribution** (`₹8,42,318` vs `₹5,86,969`) with `2,165` fewer orders!
- **Losses are heavily concentrated in two cities:** **Gurugram (−₹2,65,379.95)** and **Hyderabad (−₹2,63,896.17)** together account for **83.8%** of total night losses. At the **₹25 control delivery fee** (`₹61.99` pre-store margin), break-even requires **37.1 orders/store-night** — a threshold that **Bengaluru (`44.96`)** and **Mumbai (`40.06`)** already clear, while **Gurugram (`23.39`)** and **Hyderabad (`22.59`)** remain far below it.

---

## 2. Business Problem & Dataset Description

Zippto launched midnight-to-4 AM delivery across 16 of its 28 dark stores (4 night-enabled and 3 day-only stores per city) in Bengaluru, Mumbai, Gurugram, and Hyderabad starting **28 September 2026 (Week 9)**. Simultaneously, all **42,000** customers were randomized into `free_delivery` (`21,098`) or `control` (`20,902`).

Source files (read-only inside `data/`):
- `orders.csv`: `340,249` raw rows × `15` columns (`DELIVERED`, `REFUNDED`, `CANCELLED`).
- `customers.csv` (`42,000` rows), `experiment_assignment.csv` (`42,000` rows), `stores.csv` (`28` rows), `riders.csv` (`240` rows).
- `cost_rider_by_hour.csv`: ₹58 (`00–03`), ₹42 (`04–05`, `22–23`), ₹34 (`06–21`).
- `cost_sheet.json`: 22% gross margin on `(GMV − discount)`, ₹7 packaging/order, ₹2,300/night-enabled store/night.

---

## 3. Data Cleaning & Validation Methodology

Executed reproducibly by `src/data_cleaning.py` and `notebooks/zippto_analysis.ipynb`:

| Cleaning Step | Rows | Notes |
| :--- | :---: | :--- |
| 1. Raw rows (`orders.csv`) | `340,249` | 16 weeks, `app` + `legacy_pos` |
| 2. Deduplicate by `order_id` | `−3,702` | `1,133` exact copies + `2,569` cross-system / city-spelling duplicates (**0** conflicts after normalization) |
| 3. Remove test orders (`is_test = True`) | `−900` | All `customer_id = 'C_TEST_QA'`, `gmv = ₹1.00` |
| 4. Separate `REFUNDED` rows | `−10,005` | Re-linked via `base_order_id` (stripping `-R`); prevents **+6h** timestamp shift |
| 5. Exclude `CANCELLED` rows | `−8,661` | Official KPIs analyze delivered orders |
| **6. Final cleaned `DELIVERED` orders** | **`316,981`** | `2026-08-03 06:00:31` to `2026-11-22 23:59:33` IST |

Key data traps resolved:
- **UTC → IST conversion:** All `102,224` `legacy_pos` rows (`30.04%`, matching ISO-8601 `'Z'` suffix 1:1) converted to IST (`+05:30`).
- **City standardization:** All `13` raw city spellings (trailing spaces, lowercase, `Bombay`, `Bangalore`, `Gurgaon`, `BLR`, `Hyd`) mapped to 4 canonical cities with **0** mismatches vs `stores.csv` and `riders.csv`.
- **Refund attribution (+6h shift):** Every refund row is stamped **exactly 6 hours after** the original delivered order; linking via `base_order_id` prevented **4,303** refunds from crossing the night/day boundary and **33** from crossing the launch boundary. Only `66 / 10,005` refunds are full (`−100%`) refunds; `9,939` are partial.
- **Full store-night calendar:** All **896** store-nights (`16` night-enabled stores × `56` nights) included. **0** store-nights had zero orders (min = `10`, max = `66`).

---

## 4. All 12 Official Business Questions & Answers

All queries live in `sql/analysis_queries.sql` and match Python (`src/analysis.py`) with **28/28 PASS** checks.

| # | Business Question | Verified Answer | SQL |
| :---: | :--- | :--- | :---: |
| **Q1** | Total cleaned delivered orders (all 16 weeks) | **316,981** | `Q1` |
| **Q2** | Net GMV (GMV − refunds) by city since launch, ranked | **#1 Bengaluru:** ₹32,123,771.74<br>**#2 Mumbai:** ₹29,164,027.49<br>**#3 Gurugram:** ₹17,017,372.66<br>**#4 Hyderabad:** ₹16,815,852.52 | `Q2` |
| **Q3** | Night order share (%) since launch | **16.89%** (`29,343 / 173,726`) | `Q3` |
| **Q4** | Average GMV per order — Night vs Day | **Night:** ₹475.08 \| **Day:** ₹575.30 | `Q4` |
| **Q5** | On-time delivery % (`delivered ≤ promised`) | **Night:** 80.31% \| **Day:** 66.58% | `Q5` |
| **Q6** | Contribution margin / order (896 store-nights) | **Night:** **₹−21.52** \| **Day:** **₹97.17** | `Q6` |
| **Q7** | City with most negative CM per night order | **Hyderabad** (**₹−52.14 / night order**) | `Q7` |
| **Q8** | Night repeat rate (≥2 night orders since launch) | **85.72%** (`7,687 / 8,968` customers) | `Q8` |
| **Q9** | Refund rate (refunded GMV % of GMV) | **Night:** **2.72%** \| **Day:** **1.81%** | `Q9` |
| **Q10** | Exact duplicate order rows removed (`order_id`) | **3,702** (`3,477` delivered, `123` refunded, `102` cancelled) | `Q10` |
| **Q11** | Exact raw rows with UTC timestamps | **102,224** (`30.04%`) | `Q11` |
| **Q12** | Experiment: night orders/user & % lift | **Free delivery:** `0.7467` \| **Control:** `0.6501` \| **Lift: +14.85%** (`t = 6.39`, `p = 1.66 × 10⁻¹⁰`) | `Q12` |

---

## 5. Night Profitability Deep Dive & Refund Sensitivity

### Night P&L Summary (28 Sep – 22 Nov 2026, 29,343 Orders)
- **Net Revenue:** `₹33,36,581.57` (**₹113.71 / order**)
- **Rider Cost (`₹58/order`):** `₹17,01,894.00` (**₹58.00 / order**)
- **Packaging Cost (`₹7/order`):** `₹2,05,401.00` (**₹7.00 / order**)
- **Pre-Store Contribution:** `₹14,29,286.57` (**₹48.71 / order**)
- **Fixed Night Store Cost (`896 × ₹2,300`):** `₹20,60,800.00` (**₹70.23 / order**)
- **Headline Contribution Margin:** **`−₹6,31,513.43`** (**`₹−21.52 / order`**)

*(Note: Night orders declined slightly from **3,946 in Week 9** to **3,538 in Week 16**, widening per-order loss from `−₹18.96` to `−₹22.73`.)*

### Refund Sensitivity Analysis (Does Not Alter Headline Formula)

| Daypart | Orders | Refunded GMV | Headline CM / Order | Less 22% Refund / Order | Less 100% Refund / Order |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Night** | 29,343 | ₹3,78,998.28 | **₹−21.52** | ₹−24.36 | ₹−34.44 |
| **Day** | 144,383 | ₹15,03,782.75 | **₹97.17** | ₹94.88 | ₹86.76 |

### City-Wise & Store-Level Night Profitability

| City | Night Orders | Avg Orders / Store-Night | Total Net Revenue | Total Operating Costs | Total Night CM | CM / Night Order |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Hyderabad** | 5,061 | 22.59 | ₹5,80,268.83 | ₹8,44,165.00 | −₹2,63,896.17 | **−₹52.14** |
| **Gurugram** | 5,239 | 23.39 | ₹5,90,355.05 | ₹8,55,735.00 | −₹2,65,379.95 | **−₹50.65** |
| **Mumbai** | 8,973 | 40.06 | ₹10,14,023.42 | ₹10,98,445.00 | −₹84,421.58 | **−₹9.41** |
| **Bengaluru** | 10,070 | 44.96 | ₹11,51,934.28 | ₹11,69,750.00 | −₹17,815.72 | **−₹1.77** |

At the store level, **15 of 16 night-enabled stores lost money**. Only **`SBEN01` (Bengaluru)** achieved positive contribution (**+₹0.25/order**, `+₹636.62` total at `46.21` orders/store-night). The worst store was **`SHYD02` (Hyderabad)** at **−₹54.05/order** (`−₹67,020.58` total).

---

## 6. Key Visualisations

Charts are stored in `outputs/charts/`:
- ![Net GMV by City](../outputs/charts/01_net_gmv_by_city.png)
- ![Hourly Orders vs Rider Cost](../outputs/charts/02_orders_by_hour_ist.png)
- ![Day vs Night KPIs](../outputs/charts/03_day_vs_night_kpis.png)
- ![CM Waterfall and City Loss](../outputs/charts/04_cm_waterfall_and_cities.png)
- ![Refund Sensitivity](../outputs/charts/05_refund_sensitivity.png)
- ![Experiment Lift](../outputs/charts/06_experiment_lift.png)
- ![Weekly Night Trend & Repeat Distribution](../outputs/charts/07_weekly_night_trend_and_repeat.png)

---

## 7. Experiment Impact: Free Delivery vs Control

| Group | Assigned Users | Night Orders | Conversion % | Orders / User | Avg Fee | Avg Pre-Store CM | Total Pre-Store CM |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **free_delivery** | 21,098 | 15,754 | 21.53% | **0.7467** | ₹0.00 | **₹37.26** | ₹5,86,968.58 |
| **control** | 20,902 | 13,589 | 21.17% | **0.6501** | ₹25.00 | **₹61.99** | ₹8,42,317.99 |

- **Demand takeaway:** Free delivery increases night orders per user by **+14.85%** (highly significant, `p = 1.66 × 10⁻¹⁰`).
- **Profitability takeaway:** Because average basket size (`₹475.54` vs `₹474.54`) and refund rates (`2.70%` vs `2.73%`) barely change, waiving ₹25 kills **39.9%** of pre-store contribution per order and forces a **61.7 orders/store-night** break-even hurdle (vs **37.1** with the ₹25 fee).

---

## 8. Recommendations

1. **End blanket free night delivery immediately** — restore the ₹25 night delivery fee (or gate free delivery behind a higher minimum basket threshold, e.g., test ₹750+, to raise AOV from ₹475).
2. **Keep & optimize night operations in Bengaluru and Mumbai** — both cities already exceed the **37.1 orders/store-night** break-even threshold under the ₹25 fee (`44.96` and `40.06` orders/store-night respectively).
3. **Pause or consolidate night stores in Gurugram and Hyderabad** — reducing from 4 to 2 night-enabled stores per city (serving wider late-night radii) cuts fixed store cost in half (`−₹5,15,200` over 8 weeks across the two cities) while preserving repeat demand.
4. **Target the night refund rate (2.72% vs 1.81% day)** — investigate order accuracy / substitution / cold-chain issues on late-night shifts.
5. **Fix the data pipeline at the source** — standardize `legacy_pos` timestamps to IST or timezone-aware ISO-8601, deduplicate cross-system `order_id`s at ingestion, and enforce canonical city IDs.

---

## 9. Limitations & Future Work

- **No cross-daypart halo attribution:** This analysis measures night order profitability directly; it does not isolate whether losing night access causes customers to churn from profitable *daytime* orders (`+₹97.17/order`).
- **No basket/SKU-level data:** We cannot inspect item-level gross margins, stockouts, or why night refund rates exceed daytime by +0.91 percentage points.
- **No marketing/acquisition spend:** Customer acquisition costs and incremental store-lease/utility details beyond the ₹2,300/night cost sheet are excluded.
- **Next steps:** Run a **minimum-order-value (MOV) fee-waiver A/B test**, track **30/60/90-day daytime retention** for night customers vs matched non-night users, and pilot **hub consolidation** (4 → 2 night hubs) in Gurugram and Hyderabad.
