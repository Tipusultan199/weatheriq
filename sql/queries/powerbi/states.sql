-- Building permits (real, Census Bureau) next to sales of the last 12 months (synthetic), by state
SELECT m.state, m.state_name, r.region_id, m.division, m.permits_12m, m.permits_prior_12m, m.distributors, m.net_sales_12m,
       round((m.net_sales_12m / m.penetration_index)::numeric, 2) AS average_sales_12m, round(m.headroom_usd::numeric, 2) AS headroom, m.rank, m.position
FROM mart.market_scores m
JOIN (SELECT region, dense_rank() OVER (ORDER BY region) AS region_id FROM (SELECT DISTINCT region FROM market.states) q) r USING (region) ORDER BY m.state;
