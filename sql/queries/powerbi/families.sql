-- Product families with the estimated price elasticity
SELECT dense_rank() OVER (ORDER BY f.family) AS family_id, f.family, round(e.estimate::numeric, 6) AS price_elasticity
FROM (SELECT DISTINCT family FROM core.products) f JOIN mart.elasticity e USING (family) ORDER BY f.family;
