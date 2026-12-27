-- ============================================================================
-- Zippto Night Owl: Are Late-Night Orders Making or Losing Money?
-- SQL Analysis Queries (SQLite Dialect) — All 12 Business Questions
-- ============================================================================
-- Tables loaded into data/processed/zippto.db by notebooks/zippto_analysis.ipynb:
--   - orders_raw            : Untouched raw orders.csv (340,249 rows)
--   - orders_clean          : Deduplicated, non-test, DELIVERED orders with IST timestamps,
--                             canonical city names, and linked refund_amount (all 16 weeks)
--   - refunds_clean         : Deduplicated REFUNDED rows linked to original order_id
--   - customers             : customers.csv (42,000 rows)
--   - stores                : stores.csv (28 rows; 16 night_enabled = 1)
--   - riders                : riders.csv (240 rows)
--   - experiment_assignment : experiment_assignment.csv (42,000 rows)
--   - cost_rider_by_hour    : cost_rider_by_hour.csv (24 rows)
--   - store_nights_calendar : Full 16 night-enabled stores x 56 nights (2026-09-28 to 2026-11-22)
--                             = 896 store-nights (includes zero-order store-nights)
--
-- Cost Sheet Parameters (from data/cost_sheet.json):
--   - gross_margin_on_goods                 = 0.22
--   - packaging_cost_per_order              = 7.0 INR
--   - night_store_cost_per_store_per_night  = 2300.0 INR
--   - Net revenue = 0.22 * (gmv - discount) + delivery_fee
--
-- Business Definitions (from data/questions.md):
--   - Night        : order placed between 00:00 and 04:00 IST (order_hour_ist IN (0, 1, 2, 3))
--   - Day          : all other hours (order_hour_ist BETWEEN 4 AND 23)
--   - Since launch : order placed on or after '2026-09-28 00:00:00' IST (is_since_launch = 1)
-- ============================================================================


-- >>> QUERY: Q1 <<<
-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT
    COUNT(*) AS cleaned_delivered_orders
FROM orders_clean;


-- >>> QUERY: Q2 <<<
-- Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
WITH city_gmv AS (
    SELECT
        city,
        COUNT(*) AS delivered_orders,
        SUM(gmv) AS gross_gmv,
        SUM(refund_amount) AS refunded_gmv,
        SUM(gmv - refund_amount) AS net_gmv
    FROM orders_clean
    WHERE is_since_launch = 1
    GROUP BY city
)
SELECT
    RANK() OVER (ORDER BY net_gmv DESC) AS city_rank,
    city,
    delivered_orders,
    ROUND(gross_gmv, 2) AS gross_gmv,
    ROUND(refunded_gmv, 2) AS refunded_gmv,
    ROUND(net_gmv, 2) AS net_gmv
FROM city_gmv
ORDER BY city_rank;


-- >>> QUERY: Q3 <<<
-- Q3: What share of orders since launch are night orders (%)?
SELECT
    COUNT(*) AS total_orders_since_launch,
    SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) AS night_orders,
    SUM(CASE WHEN is_night = 0 THEN 1 ELSE 0 END) AS day_orders,
    ROUND(
        100.0 * SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) / COUNT(*),
        4
    ) AS night_order_share_pct
FROM orders_clean
WHERE is_since_launch = 1;


-- >>> QUERY: Q4 <<<
-- Q4: What is the average order value (GMV) of night orders and of day orders since launch?
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS total_gmv,
    ROUND(AVG(gmv), 2) AS avg_order_value_gmv
FROM orders_clean
WHERE is_since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;


-- >>> QUERY: Q5 <<<
-- Q5: What is the on-time % (delivered within promised minutes) for night and day since launch?
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(*) AS orders,
    SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(
        100.0 * SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) / COUNT(*),
        4
    ) AS on_time_pct,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_minutes,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_minutes
FROM orders_clean
WHERE is_since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;


-- >>> QUERY: Q6 <<<
-- Q6: What is the contribution margin per order for night and day since launch?
-- Headline definition (exact cost_sheet.json formula):
--   Contribution Margin = [0.22 * (gmv - discount) + delivery_fee]
--                         - rider_cost_per_order - 7.0 - night_store_cost
-- Night store cost = 2300 INR * ALL 896 store-nights (16 night-enabled stores x 56 nights),
-- INCLUDING store-nights with zero orders.
WITH order_economics AS (
    SELECT
        o.is_night,
        (0.22 * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        c.rider_cost_per_order AS rider_cost,
        7.0 AS packaging_cost
    FROM orders_clean o
    INNER JOIN cost_rider_by_hour c
        ON o.order_hour_ist = c.hour
    WHERE o.is_since_launch = 1
),
store_night_totals AS (
    SELECT
        COUNT(*) AS total_store_nights,
        COUNT(*) * 2300.0 AS total_night_store_cost
    FROM store_nights_calendar
),
daypart_agg AS (
    SELECT
        is_night,
        COUNT(*) AS orders,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost
    FROM order_economics
    GROUP BY is_night
)
SELECT
    CASE WHEN d.is_night = 1 THEN 'Night' ELSE 'Day' END AS daypart,
    d.orders,
    ROUND(d.total_net_revenue, 2) AS total_net_revenue,
    ROUND(d.total_rider_cost, 2) AS total_rider_cost,
    ROUND(d.total_packaging_cost, 2) AS total_packaging_cost,
    ROUND(CASE WHEN d.is_night = 1 THEN s.total_night_store_cost ELSE 0.0 END, 2) AS total_night_store_cost,
    CASE WHEN d.is_night = 1 THEN s.total_store_nights ELSE 0 END AS store_nights_charged,
    ROUND(
        d.total_net_revenue - d.total_rider_cost - d.total_packaging_cost
        - CASE WHEN d.is_night = 1 THEN s.total_night_store_cost ELSE 0.0 END,
        2
    ) AS total_contribution_margin,
    ROUND(
        (d.total_net_revenue - d.total_rider_cost - d.total_packaging_cost
        - CASE WHEN d.is_night = 1 THEN s.total_night_store_cost ELSE 0.0 END) / d.orders,
        2
    ) AS contribution_margin_per_order
FROM daypart_agg d
CROSS JOIN store_night_totals s
ORDER BY d.is_night DESC;


-- >>> QUERY: Q7 <<<
-- Q7: Which city has the most negative contribution margin per night order?
WITH city_night_orders AS (
    SELECT
        o.city,
        COUNT(*) AS night_orders,
        SUM(0.22 * (o.gmv - o.discount) + o.delivery_fee) AS total_net_revenue,
        SUM(c.rider_cost_per_order) AS total_rider_cost,
        COUNT(*) * 7.0 AS total_packaging_cost
    FROM orders_clean o
    INNER JOIN cost_rider_by_hour c
        ON o.order_hour_ist = c.hour
    WHERE o.is_since_launch = 1
      AND o.is_night = 1
    GROUP BY o.city
),
city_store_nights AS (
    SELECT
        city,
        COUNT(*) AS store_nights,
        COUNT(*) * 2300.0 AS total_night_store_cost
    FROM store_nights_calendar
    GROUP BY city
)
SELECT
    o.city,
    o.night_orders,
    s.store_nights,
    ROUND(o.total_net_revenue, 2) AS total_net_revenue,
    ROUND(o.total_rider_cost, 2) AS total_rider_cost,
    ROUND(o.total_packaging_cost, 2) AS total_packaging_cost,
    ROUND(s.total_night_store_cost, 2) AS total_night_store_cost,
    ROUND(
        o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost - s.total_night_store_cost,
        2
    ) AS total_contribution_margin,
    ROUND(
        (o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost - s.total_night_store_cost)
        / o.night_orders,
        2
    ) AS cm_per_night_order
FROM city_night_orders o
INNER JOIN city_store_nights s
    ON o.city = s.city
ORDER BY cm_per_night_order ASC;


-- >>> QUERY: Q8 <<<
-- Q8: Night repeat rate — of customers with >= 1 night order since launch, what % placed 2+?
WITH night_customer_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS night_order_count
    FROM orders_clean
    WHERE is_since_launch = 1
      AND is_night = 1
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(
        100.0 * SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) / COUNT(*),
        4
    ) AS night_repeat_rate_pct
FROM night_customer_orders;


-- >>> QUERY: Q9 <<<
-- Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(*) AS orders,
    SUM(CASE WHEN refund_amount > 0 THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(SUM(gmv), 2) AS total_gmv,
    ROUND(SUM(refund_amount), 2) AS total_refunded_gmv,
    ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 4) AS refund_rate_pct
FROM orders_clean
WHERE is_since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;


-- >>> QUERY: Q10 <<<
-- Q10: How many duplicate order rows did you remove?
-- Deduplication key is order_id (cross-system duplicates differ only in source_system,
-- raw timestamp format/timezone, or city spelling; 0 conflicts remain after normalization).
SELECT
    COUNT(*) AS total_raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
FROM orders_raw;


-- >>> QUERY: Q10_BREAKDOWN <<<
-- Q10 (supporting breakdown by status):
SELECT
    status,
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
FROM orders_raw
GROUP BY status
ORDER BY raw_rows DESC;


-- >>> QUERY: Q11 <<<
-- Q11: How many raw rows have timestamps stamped in UTC?
-- Cross-check both source_system = 'legacy_pos' and ISO-8601 'Z' suffix.
SELECT
    COUNT(*) AS total_raw_rows,
    SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) AS utc_rows_by_source_system,
    SUM(CASE WHEN created_at LIKE '%Z' THEN 1 ELSE 0 END) AS utc_rows_by_z_suffix,
    ROUND(100.0 * SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) / COUNT(*), 2) AS utc_share_pct
FROM orders_raw;


-- >>> QUERY: Q12 <<<
-- Q12: Experiment — night orders per assigned user (free_delivery vs control) and % lift.
WITH user_night_orders AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COUNT(o.order_id) AS night_orders
    FROM experiment_assignment e
    LEFT JOIN orders_clean o
        ON e.customer_id = o.customer_id
       AND o.is_since_launch = 1
       AND o.is_night = 1
    GROUP BY e.customer_id, e.experiment_group
),
group_summary AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(night_orders) AS total_night_orders,
        SUM(CASE WHEN night_orders > 0 THEN 1 ELSE 0 END) AS users_with_night_order,
        1.0 * SUM(night_orders) / COUNT(*) AS night_orders_per_user
    FROM user_night_orders
    GROUP BY experiment_group
)
SELECT
    g.experiment_group,
    g.assigned_users,
    g.total_night_orders,
    g.users_with_night_order,
    ROUND(g.night_orders_per_user, 6) AS night_orders_per_user,
    ROUND(
        100.0 * (
            g.night_orders_per_user
            - (SELECT night_orders_per_user FROM group_summary WHERE experiment_group = 'control')
        ) / (SELECT night_orders_per_user FROM group_summary WHERE experiment_group = 'control'),
        4
    ) AS pct_lift_vs_control
FROM group_summary g
ORDER BY g.experiment_group DESC;


-- >>> QUERY: SENSITIVITY_REFUNDS <<<
-- Bonus Sensitivity Analysis: Effect of refunds on contribution margin (since launch).
-- Compares Headline CM (exact cost_sheet.json) vs. 2 alternative refund treatments:
--   (a) Subtract full refunded GMV (worst-case: 100% of refund reduces margin)
--   (b) Subtract gross margin lost on refunded GMV (22% of refund, assuming goods cost recovered/not)
WITH order_econ AS (
    SELECT
        o.is_night,
        (0.22 * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        c.rider_cost_per_order AS rider_cost,
        7.0 AS packaging_cost,
        o.refund_amount
    FROM orders_clean o
    INNER JOIN cost_rider_by_hour c
        ON o.order_hour_ist = c.hour
    WHERE o.is_since_launch = 1
),
store_night_totals AS (
    SELECT COUNT(*) * 2300.0 AS total_night_store_cost
    FROM store_nights_calendar
),
agg AS (
    SELECT
        is_night,
        COUNT(*) AS orders,
        SUM(net_revenue) AS net_rev,
        SUM(rider_cost) AS rider,
        SUM(packaging_cost) AS pkg,
        SUM(refund_amount) AS refunds
    FROM order_econ
    GROUP BY is_night
)
SELECT
    CASE WHEN a.is_night = 1 THEN 'Night' ELSE 'Day' END AS daypart,
    a.orders,
    ROUND(
        (a.net_rev - a.rider - a.pkg - CASE WHEN a.is_night = 1 THEN s.total_night_store_cost ELSE 0.0 END)
        / a.orders, 2
    ) AS headline_cm_per_order,
    ROUND(
        (a.net_rev - a.rider - a.pkg - CASE WHEN a.is_night = 1 THEN s.total_night_store_cost ELSE 0.0 END - 0.22 * a.refunds)
        / a.orders, 2
    ) AS cm_less_22pct_refund_per_order,
    ROUND(
        (a.net_rev - a.rider - a.pkg - CASE WHEN a.is_night = 1 THEN s.total_night_store_cost ELSE 0.0 END - a.refunds)
        / a.orders, 2
    ) AS cm_less_full_refund_per_order
FROM agg a
CROSS JOIN store_night_totals s
ORDER BY a.is_night DESC;
