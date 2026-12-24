-- Q1: Cleaned delivered orders (all 16 weeks)
WITH cleaned AS (
  SELECT DISTINCT ON (order_id) *
  FROM orders
  WHERE NOT is_test
  ORDER BY order_id, source_system ASC
)
SELECT COUNT(*) AS delivered_orders_all_weeks
FROM cleaned
WHERE status = 'DELIVERED';

-- Q10: Duplicate order rows removed (non-test)
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS dup_order_rows_removed
FROM orders
WHERE NOT is_test;

-- Q11: Raw UTC rows
SELECT COUNT(*) AS raw_utc_rows
FROM orders
WHERE created_at LIKE '%Z';