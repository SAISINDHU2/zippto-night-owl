# Zippto Night Owl — Data Quality Report

Generated programmatically from `outputs/results/cleaning_audit.json` and `outputs/results/city_normalization_map.csv`.
Original source files inside `data/` were read strictly in read-only mode and remain untouched.

## 1. Before vs. After Cleaning Funnel

| Step | Row Count | Delta |
| :--- | :---: | :---: |
| 1. Raw rows (orders.csv) | 340,249 | +0 |
| 2. Deduplicate by order_id | 336,547 | -3,702 |
| 3. Remove test orders (is_test=True) | 335,647 | -900 |
| 4. Separate REFUNDED rows (linked by order_id) | 325,642 | -10,005 |
| 5. Exclude CANCELLED rows | 316,981 | -8,661 |
| 6. Final cleaned DELIVERED orders | 316,981 | +0 |

## 2. Duplicate Record Analysis (`orders.csv`)

- **Total raw rows:** `340,249`
- **Unique `order_id`s:** `336,547`
- **Exact duplicates (all 15 columns):** `1,133`
- **Duplicate `order_id` rows removed (Q10):** **`3,702`**
- **Cross-system / city-spelling duplicates caught beyond exact copies:** `2,569`
- **By status:** `CANCELLED`: 102, `DELIVERED`: 3,477, `REFUNDED`: 123

## 3. Timestamp & Timezone Audit

- **Raw UTC rows (`source_system = 'legacy_pos'` / `'Z'` suffix) (Q11):** **`102,224`** (`30.04%`)
- **Raw IST rows (`source_system = 'app'`):** `238,025`
- **Cleaned delivered timestamp span (IST):** `2026-08-03 06:00:31` to `2026-11-22 23:59:33`
- **Launch timestamp cutoff (IST):** `2026-09-28 00:00:00`

## 4. City Spelling Normalization (13 Raw Variants → 4 Canonical Cities)

| Raw Spelling | Canonical City | Raw Rows | Leading/Trailing Space | Non-Canonical |
| :--- | :--- | :---: | :---: | :---: |
| `'Bengaluru'` | Bengaluru | 80,300 | No | No |
| `'bengaluru '` | Bengaluru | 11,624 | Yes | Yes |
| `'Bangalore'` | Bengaluru | 11,578 | No | Yes |
| `'BLR'` | Bengaluru | 11,501 | No | Yes |
| `'Gurugram'` | Gurugram | 42,640 | No | No |
| `'Gurgaon'` | Gurugram | 9,228 | No | Yes |
| `'gurugram'` | Gurugram | 9,088 | No | Yes |
| `'Hyderabad'` | Hyderabad | 42,111 | No | No |
| `'hyderabad '` | Hyderabad | 9,041 | Yes | Yes |
| `'Hyd'` | Hyderabad | 9,035 | No | Yes |
| `'Mumbai'` | Mumbai | 72,839 | No | No |
| `'Bombay'` | Mumbai | 15,687 | No | Yes |
| `'mumbai'` | Mumbai | 15,577 | No | Yes |

## 5. Missing Values (Raw `orders.csv`)

| Column | Missing Rows | % of Raw Rows | Interpretation |
| :--- | :---: | :---: | :--- |
| `promo_code` | 280,899 | 82.56% | No promo code applied |
| `delivered_minutes` | 18,921 | 5.56% | Missing only on CANCELLED/REFUNDED (0 missing on DELIVERED) |

## 6. Test Orders, Refunds & Relational Integrity

- **Test rows removed (deduplicated, `is_test = True`, `customer_id = 'C_TEST_QA'`):** `900` (`917` raw)
- **Deduplicated `REFUNDED` rows:** `10,005` (`66` full / `9,939` partial)
- **Unlinked refund rows:** `0` (100% matched via `base_order_id`)
- **Refund timestamp offset:** exactly `+6.0` hours after original delivered order
- **Misclassifications prevented by linking:** `4,303` night/day shifts & `33` launch-boundary shifts
- **Missing foreign keys (Customer / Store / Rider / Experiment):** `0 / 0 / 0 / 0`
- **Store-city / Rider-city mismatches:** `0 / 0`
- **Store-night calendar:** `896` store-nights (`16` stores × `56` nights), `0` zero-order store-nights (min `10`, max `66` orders/store-night)
