-- A later event cannot affect a snapshot, even if it will be out of window.
CREATE TEMP TABLE classified AS
SELECT r.*, s.ordered_on,
    CASE
        WHEN r.returned_on > :as_of THEN 'future'
        WHEN julianday(r.returned_on) - julianday(s.ordered_on) > :days THEN 'late'
        ELSE 'counted'
    END AS disposition
FROM return_events AS r
JOIN sales AS s USING (order_id, sku);
