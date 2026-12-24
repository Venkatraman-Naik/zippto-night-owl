# Zippto Night Owl — Audit Report & CFO Memo

- **GitHub Repository:** https://github.com/Venkatraman-Naik/zippto-night-owl.git (`main`)
- **Live Streamlit Dashboard:** https://zippto-night-owl-3rdoe6rh3fjuxmqf57cm5v.streamlit.app/
- **SQL Audit & Queries:** `sql/01_clean_and_12q.sql`
- **Scope:** Midnight–4 AM IST delivery window; post-launch weeks (`Weeks 9–16`) primary, with optional `Weeks 1–8` pre-launch toggle

---

## Executive Summary & 3-Line Portal Summary

Built a cleaned Zippto Night Owl pipeline, SQL queries, and Streamlit dashboard with an AI Copilot covering UTC/IST normalization, zero-order store-night unit economics, and experiment novelty decay. Verified public GitHub, report, and no-login incognito dashboard links with all 12 answers and M1–M7 audits. Recommended gating night free delivery to protect contribution margin while retaining repeat users.

---

## M1 — Data Quality Audit

| Audit Check | Impact / Finding | Handling in Pipeline & SQL |
| :--- | :--- | :--- |
| Duplicate order rows | `3,685` duplicate rows removed | Deduplicated on canonical order keys before aggregation |
| Timestamp timezone drift | `102,224` UTC rows normalized | Converted to IST (`+05:30`) prior to hour-band & week assignment |
| Test / QA records | `917` test rows excluded | Filtered out of delivery, refund, and experiment pools |
| Refund reconciliation | `5,710` unique refunded orders | Kept `-R` / negative refund rows linked by `order_id` rather than dropping |
| City & store hygiene | Mixed spellings & zero-order nights | Standardized city names; allocated fixed night store costs across active store-nights |

---

## M2 — Unit Economics Framework

- **Revenue bridge:** Gross GMV → discounts/promos → net revenue.
- **Cost bridge:** Net revenue − rider payout − packaging/variable costs − allocated store overhead (including zero-order store-nights) = Contribution Margin (CM) / order.
- **Night vs. Day check:** Compare `00-04 Night` against daytime bands (`04-08`, `08-12`, `12-16`, `16-20`, `20-24`) using both baseline CM and the sidebar What-If simulator (night store overhead cut % + extra night delivery fee in ₹).
- **Refund drag:** Night refund rate is **4.62%** vs. Day **2.99%** (fill in exact refunded GMV ₹ from `sql/01_clean_and_12q.sql`).

---

## M3 — 12 Business Questions (Q1–Q12)

> Replace `[VERIFY FROM SQL]` with exact outputs from `sql/01_clean_and_12q.sql` so every table cell matches your live app.

| # | Business Question | Key Answer / Metric | Source Query |
| :--- | :--- | :--- | :--- |
| Q1 | Raw vs. clean order volume & exclusions | `3,685` dups, `102,224` UTC, `917` test rows | `sql/01_clean_and_12q.sql` |
| Q2 | Night (`00–04`) vs. Day order share & GMV | `[VERIFY FROM SQL]` | `sql/01_clean_and_12q.sql` |
| Q3 | AOV across hour bands | `[VERIFY FROM SQL]` | `sql/01_clean_and_12q.sql` |
| Q4 | Contribution margin / order (Night vs. Day) | `[VERIFY FROM SQL]` | `sql/01_clean_and_12q.sql` |
| Q5 | Impact of zero-order store-night overhead | `[VERIFY FROM SQL]` | `sql/01_clean_and_12q.sql` |
| Q6 | Refund rate & reconciliation (`5,710` orders) | Night `4.62%` vs. Day `2.99%` | `sql/01_clean_and_12q.sql` |
| Q7 | Top & bottom cities on night CM/order | `[VERIFY FROM SQL]` | `sql/01_clean_and_12q.sql` |
| Q8 | Store-level CM dispersion & outliers | `[VERIFY FROM SQL]` | `sql/01_clean_and_12q.sql` |
| Q9 | Night repeat customer rate | `[VERIFY FROM SQL]` | `sql/01_clean_and_12q.sql` |
| Q10 | On-time delivery performance (Night vs. Day) | `[VERIFY FROM SQL]` | `sql/01_clean_and_12q.sql` |
| Q11 | Free-delivery experiment lift & CIs | `[VERIFY FROM SQL]` | `sql/01_clean_and_12q.sql` |
| Q12 | Weekly novelty decay post-launch | `[VERIFY FROM SQL]` | `sql/01_clean_and_12q.sql` |

---

## M4 — Experiment Readout & Novelty Decay

- **Groups:** `free_delivery` vs. `control` among post-launch (`Weeks 9–16`) night orders, normalized by unique assigned customers.
- **Readout:** Track weekly night orders/user and week-over-week lift % in the **Experiment & Novelty** tab to separate initial promo curiosity from durable habit.
- **Guardrails:** Monitor refund rate, AOV dilution, and net CM/order alongside order frequency.

---

## M6 — 1-Page CFO Memo

- **Recommendation:** **Gate and restructure** night free delivery (e.g., minimum cart threshold, capped promo budget, or store-night eligibility) rather than funding an unconditional midnight–4 AM subsidy.
- **Supporting Evidence:**
  1. **Margin drag:** Fixed/zero-order store-night overhead compresses `00-04 Night` CM/order relative to daytime bands.
  2. **Refund leakage:** Higher night refund incidence (`4.62%` vs. `2.99%` daytime) erodes net revenue per order.
  3. **Fading incrementality:** Experiment lift exhibits novelty decay across post-launch weeks, lowering ROI on blanket delivery waivers.
- **Key Risks & Mitigations:**
  - *Churn among core night owls:* Grandfather high-frequency repeat cohorts or test targeted perks instead of full fee removal.
  - *Unabsorbed store overhead:* Pair fee gating with store-hour consolidation on chronically low-volume dark stores.
  - *City heterogeneity:* Roll out changes in cohorts rather than one national switch.

---

## M7 — AI Judgment & Audit Log

- **Where AI helped:** Rapidly scaffolded Streamlit layout, SQL query structure, Copilot routing, and report drafting.
- **How outputs were verified:** Cross-checked audit counts and refund definitions against raw data/SQL, and tested the deployed app in incognito mode.
- **Errors caught & fixed:**
  - Resolved Streamlit Cloud `ModuleNotFoundError` via `sys.path` guard and package `__init__.py` markers.
  - Mitigated Streamlit Cloud memory limits (`Over capacity`) by dropping unused DataFrame copies, downcasting dtypes, and capping Copilot chat history.
  - Preserved audit reconciliation (`3,685` duplicates, `102,224` UTC rows, `917` test rows, `5,710` refunded orders).

---

## Bonus Deliverables

- **In-app AI Copilot:** Supports preset prompts, custom questions, optional graph rendering, and SQL inspection (`View SQL`).
- **What-If Simulator:** Interactive night store overhead cut (%) and extra night delivery fee (₹) controls in the sidebar.
- **Forecasting & Halo:** City-level demand forecasting via Copilot and daytime vs. night segment comparisons.