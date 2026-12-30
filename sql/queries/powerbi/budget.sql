-- Budget by month, family and region. There is no budget by product or channel.
SELECT b.month, f.family_id, r.region_id, b.net_sales, b.gross_profit, b.units
FROM core.budget b
JOIN (SELECT family, dense_rank() OVER (ORDER BY family) AS family_id FROM (SELECT DISTINCT family FROM core.products) q) f USING (family)
JOIN (SELECT region, dense_rank() OVER (ORDER BY region) AS region_id FROM (SELECT DISTINCT region FROM market.states) q) r USING (region)
ORDER BY b.month, f.family_id, r.region_id;
