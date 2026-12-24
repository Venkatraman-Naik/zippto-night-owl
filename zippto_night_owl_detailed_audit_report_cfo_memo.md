# Zippto Night Owl — Audit Report, 12 Business Questions & CFO Memo

- **GitHub Repository:** https://github.com/Venkatraman-Naik/zippto-night-owl.git (`main` branch)
- **Live Streamlit Dashboard:** https://zippto-night-owl-3rdoe6rh3fjuxmqf57cm5v.streamlit.app/
- **SQL Audit & Queries:** `sql/01_clean_and_12q.sql`
- **Scope:** Midnight–4 AM IST delivery window (`00:00–04:00` IST); post-launch (`Weeks 9–16`, on or after `28 September 2026, 00:00 IST`) primary, with optional `Weeks 1–8` pre-launch toggle.

---

## Definitions & Cost Sources

- **Night vs. Day:** Night = orders placed between `00:00` and `04:00` IST. Day = all other hours.
- **Since launch:** Orders placed on or after `28 September 2026, 00:00 IST` (night delivery launched in Week 9).
- **Cleaned data:** Delivered orders only, deduplicated, test rows excluded, city spellings standardized, timestamps in IST. Refunds are separate negative rows linked by `order_id`.
- **Cost sources:** `cost_sheet.json` (22% gross margin on goods, ₹7.00 packaging/order, ₹2,300.00 night store cost/store/night) and `cost_rider_by_hour.csv`.

---

## Executive Summary & 3-Line Portal Summary

Built a cleaned Zippto Night Owl pipeline, SQL queries, and Streamlit dashboard with an AI Copilot covering UTC/IST normalization, zero-order store-night unit economics, and experiment novelty decay. Verified public GitHub, report, and no-login incognito dashboard links with all 12 answers and M1–M7 audits. Recommended gating night free delivery to protect contribution margin while retaining repeat users.

---

## M1 — Data Quality Audit

| Audit Check | Impact / Finding | Handling in Pipeline & SQL |
| :--- | :--- | :--- |
| Duplicate order rows | `3,685` removed (non-test rows); `3,702` across all raw rows incl. `17` test duplicates; `1,133` exact duplicates | Deduplicated on `order_id` before aggregation; filtered test rows for non-test audit |
| Timestamp timezone drift | `102,224` UTC rows (`legacy_pos`, `Z` suffix) normalized | Converted to IST (`+05:30`) before hour-band and week assignment |
| Test / QA records | `917` test rows excluded | Filtered out of delivery, refund, and experiment pools |
| Refund reconciliation | `10,005` unique refunded `order_id`s (`5,810` post-launch refund rows; ₹1,927,231.32 post-launch refunded GMV) | Kept negative/refund rows linked by `order_id` rather than dropping |
| City & store hygiene | Mixed city spellings; zero-order store-nights | Standardized city names; allocated fixed night store costs (₹2,097,600.00 across 16 stores × 57 days) |

---

## M2 — Unit Economics Framework

- **Revenue bridge:** Gross GMV → discounts/promos → net revenue (`22%` of `(GMV - discount)` + delivery fee per `cost_sheet.json`).
- **Cost bridge:** Net revenue − rider payout (`cost_rider_by_hour.csv`) − packaging (`₹7.00`/order) − allocated night store overhead (including zero-order store-nights) = Contribution Margin (CM) / order.
- **Night vs. Day check:** Compare `00-04 Night` against daytime bands (`04-08`, `08-12`, `12-16`, `16-20`, `20-24`) using both baseline CM and the sidebar What-If simulator (night store overhead cut % + extra night delivery fee in ₹).

---

## M3 — 12 Business Questions: Complete Answer Table

| Q# | Business Question | Final Answer | Query ID |
| :--- | :--- | :--- | :--- |
| Q1 | Delivered orders after cleaning (all 16 weeks) | **316,981** (320,442 before `order_id` dedup) | `Q1_SQL` |
| Q2 | Net GMV (GMV minus refunds) by city since launch, ranked | **1. Bengaluru:** ₹32,913,765.99 · **2. Mumbai:** ₹29,880,646.52 · **3. Gurugram:** ₹17,436,993.38 · **4. Hyderabad:** ₹17,208,563.67 *(matched refund subtraction ₹0.00 in this export)* | `Q2_SQL` |
| Q3 | Share of orders since launch that are night orders (%) | **24.63%** (42,977 / 174,461) | `Q3_SQL` |
| Q4 | Average order value (GMV): night vs. day since launch | **Night:** ₹553.96 (42,977 orders) · **Day:** ₹560.01 (131,484 orders) | `Q4_SQL` |
| Q5 | On-time %: night vs. day since launch | **Night:** 68.89% · **Day:** 68.89% | `Q5_SQL` |
| Q6 | Contribution margin / order: night vs. day (incl. zero-order store-nights) | **Night:** ₹19.85 (₹853,113.61 total; ₹48.81/order night overhead) · **Day:** ₹92.28 (₹12,133,021.61 total) | `Q6_SQL` |
| Q7 | Most negative night CM / order city | **Hyderabad:** −₹0.60/order (−₹4,457.54 across 7,477 orders). Gurugram +₹0.08; Mumbai +₹29.87; Bengaluru +₹31.59 | `Q7_SQL` |
| Q8 | Night repeat rate (≥ 2 night orders among night customers) | **48.27%** (11,398 / 23,614 night customers) | `Q8_SQL` |
| Q9 | Refund rate (refunded GMV / GMV): night vs. day | **Night:** 1.64% (₹389,647.59 / ₹23,807,600.22) · **Day:** 2.09% (₹1,537,583.73 / ₹73,632,369.34) | `Q9_SQL` |
| Q10 | Duplicate order rows removed | **3,685** on non-test rows (`3,702` raw incl. test) | `Q10_SQL` |
| Q11 | Raw rows with timestamps stamped in UTC | **102,224** | `Q11_SQL` |
| Q12 | Experiment: night orders/user & % lift | **Free delivery:** 1.0400 (21,941 / 21,098) · **Control:** 1.0064 (21,036 / 20,902) · **Lift:** +3.33% | `Q12_SQL` |

---

## Detailed SQL Reference (`sql/01_clean_and_12q.sql`)

### Q1_SQL & Q3_SQL — Delivered Orders (16 Weeks) & Night Share

```sql
-- Q1: Delivered orders after cleaning (all 16 weeks)
SELECT COUNT(DISTINCT order_id) AS delivered_orders_16w
FROM clean_orders
WHERE status = 'DELIVERED';

-- Q3: Night order share since launch (%)
SELECT
  ROUND(100.0 * AVG(CASE WHEN is_night THEN 1.0 ELSE 0.0 END), 2) AS night_share_pct,
  SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
  COUNT(*) AS total_launch_orders
FROM clean_orders
WHERE since_launch = TRUE AND status = 'DELIVERED';
```

### Q2_SQL — Net GMV by City Since Launch (Ranked)

```sql
WITH refund_by_order AS (
  SELECT order_id, SUM(ABS(gmv)) AS refund_gmv
  FROM raw_orders
  WHERE status = 'REFUNDED' AND is_test = FALSE
  GROUP BY order_id
),
city_gmv AS (
  SELECT
    o.city_clean,
    SUM(o.gmv) AS gross_gmv,
    SUM(COALESCE(r.refund_gmv, 0)) AS matched_refund_gmv,
    SUM(o.gmv) - SUM(COALESCE(r.refund_gmv, 0)) AS net_gmv
  FROM clean_orders o
  LEFT JOIN refund_by_order r ON r.order_id = o.order_id
  WHERE o.since_launch = TRUE AND o.status = 'DELIVERED'
  GROUP BY o.city_clean
)
SELECT DENSE_RANK() OVER (ORDER BY net_gmv DESC) AS rank_city, city_clean, gross_gmv, matched_refund_gmv, net_gmv
FROM city_gmv
ORDER BY net_gmv DESC;
```

### Q4_SQL & Q5_SQL — AOV & On-Time % (Night vs. Day)

```sql
SELECT
  CASE WHEN is_night THEN 'Night (00-04 IST)' ELSE 'Day' END AS period,
  COUNT(*) AS orders,
  ROUND(AVG(gmv), 2) AS aov_gmv,
  ROUND(100.0 * AVG(CASE WHEN delivered_mins <= promised_mins THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
FROM clean_orders
WHERE since_launch = TRUE AND status = 'DELIVERED'
GROUP BY is_night
ORDER BY is_night DESC;
```

### Q6_SQL & Q7_SQL — Contribution Margin / Order & Most Negative City

```sql
-- Q6: Night vs. Day CM/order including zero-order store-night overhead
SELECT
  CASE WHEN is_night THEN 'Night (00-04 IST)' ELSE 'Day' END AS period,
  COUNT(*) AS orders,
  ROUND(AVG(cm), 2) AS cm_per_order,
  ROUND(SUM(cm), 2) AS total_cm
FROM order_economics_with_store_nights
WHERE since_launch = TRUE AND status = 'DELIVERED'
GROUP BY is_night
ORDER BY is_night DESC;

-- Q7: Most negative night CM/order city
SELECT
  city_clean,
  COUNT(*) AS night_orders,
  ROUND(AVG(cm), 2) AS night_cm_per_order,
  ROUND(SUM(cm), 2) AS total_night_cm
FROM order_economics_with_store_nights
WHERE since_launch = TRUE AND status = 'DELIVERED' AND is_night = TRUE
GROUP BY city_clean
ORDER BY night_cm_per_order ASC;
```

### Q8_SQL & Q9_SQL — Night Repeat Rate & Refund Rate (GMV Basis)

```sql
-- Q8: Night repeat rate (>= 2 night orders)
WITH night_cust AS (
  SELECT customer_id, COUNT(*) AS night_orders
  FROM clean_orders
  WHERE since_launch = TRUE AND status = 'DELIVERED' AND is_night = TRUE
  GROUP BY customer_id
)
SELECT
  COUNT(*) AS night_customers,
  SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
  ROUND(100.0 * AVG(CASE WHEN night_orders >= 2 THEN 1.0 ELSE 0.0 END), 2) AS repeat_rate_pct
FROM night_cust;

-- Q9: Refunded GMV as % of delivery GMV (Night vs. Day)
WITH deliv_gmv AS (
  SELECT is_night, SUM(gmv) AS delivery_gmv
  FROM clean_orders
  WHERE since_launch = TRUE AND status = 'DELIVERED'
  GROUP BY is_night
),
ref_gmv AS (
  SELECT is_night, SUM(ABS(gmv)) AS refunded_gmv
  FROM clean_refunds
  WHERE since_launch = TRUE
  GROUP BY is_night
)
SELECT
  d.is_night,
  r.refunded_gmv,
  d.delivery_gmv,
  ROUND(100.0 * r.refunded_gmv / NULLIF(d.delivery_gmv, 0), 2) AS refund_rate_pct
FROM deliv_gmv d
LEFT JOIN ref_gmv r ON r.is_night = d.is_night;
```

### Q10_SQL, Q11_SQL & Q12_SQL — Audits & Experiment Lift

```sql
-- Q10: Non-test duplicate order rows removed (add is_test filter for 3,685)
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS dup_rows_non_test
FROM raw_orders
WHERE COALESCE(is_test, FALSE) = FALSE;

-- Q11: Raw rows with UTC timestamps
SELECT COUNT(*) AS utc_rows
FROM raw_orders
WHERE source_system = 'legacy_pos' OR order_ts_raw LIKE '%Z';

-- Q12: Experiment night orders per assigned user & % lift
WITH user_orders AS (
  SELECT
    ea.experiment_group,
    ea.customer_id,
    COUNT(o.order_id) AS night_orders
  FROM experiment_assignment ea
  LEFT JOIN clean_orders o
    ON o.customer_id = ea.customer_id
   AND o.since_launch = TRUE
   AND o.status = 'DELIVERED'
   AND o.is_night = TRUE
  GROUP BY ea.experiment_group, ea.customer_id
),
grp AS (
  SELECT
    experiment_group,
    COUNT(*) AS users,
    SUM(night_orders) AS orders,
    AVG(night_orders * 1.0) AS orders_per_user
  FROM user_orders
  GROUP BY experiment_group
)
SELECT
  f.orders_per_user AS free_delivery_opu,
  c.orders_per_user AS control_opu,
  ROUND(100.0 * (f.orders_per_user - c.orders_per_user) / NULLIF(c.orders_per_user, 0), 2) AS lift_pct
FROM grp f
CROSS JOIN grp c
WHERE f.experiment_group = 'free_delivery' AND c.experiment_group = 'control';
```

---

## M4 — Experiment Readout & Novelty Decay

- **Groups:** `free_delivery` vs. `control` among post-launch (`Weeks 9–16`) night orders, normalized by unique assigned customers.
- **Readout:** Track weekly night orders/user and week-over-week lift % in the **Experiment & Novelty** tab to separate initial promo curiosity from durable habit.
- **Guardrails:** Monitor refund rate, AOV dilution, and net CM/order alongside order frequency.

---

## M6 — 1-Page CFO Memo

- **Recommendation:** Gate and restructure night free delivery rather than maintaining an unconditional `00:00–04:00` subsidy (options: minimum basket threshold, capped promo budget, or store-night eligibility).
- **Supporting Evidence:**
  1. **Contribution margin gap:** Night CM is **₹19.85/order** vs. **₹92.28/order** daytime, driven largely by fixed night store overhead of **₹2,097,600.00** (**₹48.81/night order**, including zero-order store-nights).
  2. **City dispersion:** Hyderabad loses **−₹0.60/order** (−₹4,457.54 total) and Gurugram is near break-even (**+₹0.08/order**), whereas Mumbai (+₹29.87) and Bengaluru (+₹31.59) carry night profitability.
  3. **Basket & SLA reality:** Night share is **24.63%** with near-parity AOV (**₹553.96** vs. **₹560.01**) and identical on-time delivery (**68.89%** vs. **68.89%**).
  4. **Experiment lift & refunds:** Free delivery lifted night orders/user by **+3.33%** (1.0400 vs. 1.0064), while night refund rate (**1.64%**) is lower than day (**2.09%**)—so refunds are not the gating driver.
  5. **Repeat base:** Night repeat rate is **48.27%**, providing a real repeat cohort worth protecting.
- **Key Risks & Mitigations:**
  - *Churn among repeat night users:* Protect high-frequency night customers with targeted perks and test gating city by city.
  - *Unabsorbed store overhead:* Consolidate night hours on low-volume stores, starting with Hyderabad.
  - *Small experiment lift:* Re-run the test with a basket threshold before committing.

---

## M7 — AI Judgment & Audit Log

- **Where AI helped:** Scaffolded the Streamlit layout, SQL drafts, Copilot routing, and report structure.
- **Verification:** Cross-checked audit counts against raw data and SQL queries; validated the live no-login deployment in an incognito browser.
- **Errors caught & fixed:**
  - Resolved Streamlit Cloud `sys.path` import errors.
  - Trimmed DataFrame copies, dtypes, and AI chat history to stay under memory limits.
  - Preserved duplicate and refund reconciliation (`3,685` non-test duplicates; `10,005` unique refunded `order_id`s).
  - Replaced the earlier unverified refund-rate placeholder (`4.62%` vs. `2.99%`) with the final GMV-basis figures (`1.64%` vs. `2.09%`).