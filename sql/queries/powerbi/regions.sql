-- US Census regions
SELECT dense_rank() OVER (ORDER BY region) AS region_id, region FROM (SELECT DISTINCT region FROM market.states) q ORDER BY region;
