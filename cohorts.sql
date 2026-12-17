-- Bind :as_of to an inclusive ISO date, :days to a nonnegative integer.
-- :by_sku is 1 for the breakdown, 0 for pooled counts across all SKUs.
-- Never sum sold units across the raw one-to-many join.
WITH eligible AS (
    SELECT order_id, sku, SUM(units) AS returned
    FROM classified
    WHERE disposition = 'counted'
    GROUP BY order_id, sku
),
lines AS (
    SELECT substr(s.ordered_on, 1, 7) AS month,
           CASE WHEN :by_sku THEN s.sku ELSE 'ALL' END AS sku,
           s.units AS sold, COALESCE(e.returned, 0) AS returned,
           julianday(:as_of) - julianday(s.ordered_on) < :days AS is_open
    FROM sales AS s
    LEFT JOIN eligible AS e USING (order_id, sku)
    WHERE s.ordered_on <= :as_of
),
cohorts AS (
    SELECT month, sku, SUM(sold) AS sold, SUM(returned) AS returned,
           SUM(sold * is_open) AS open_units,
           SUM((sold - returned) * is_open) AS still_returnable
    FROM lines
    GROUP BY month, sku
),
-- Deliberately mismatched comparison: same eligible events, by event month.
calendar AS (
    SELECT substr(returned_on, 1, 7) AS month,
           CASE WHEN :by_sku THEN sku ELSE 'ALL' END AS sku,
           SUM(units) AS calendar_returns
    FROM classified
    WHERE disposition = 'counted'
    GROUP BY 1, 2
)
SELECT c.*, COALESCE(k.calendar_returns, 0) AS calendar_returns
FROM cohorts AS c
LEFT JOIN calendar AS k USING (month, sku)
ORDER BY c.month, c.sku;
