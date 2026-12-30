-- Unit forecast for the next 12 months by family, chosen model, with 80% and 95% intervals
SELECT m.month, f.family_id, round(m.forecast::numeric) AS units, round(m.lo80::numeric) AS low_80, round(m.hi80::numeric) AS high_80,
       round(m.lo95::numeric) AS low_95, round(m.hi95::numeric) AS high_95
FROM mart.forecast m
JOIN (SELECT family, dense_rank() OVER (ORDER BY family) AS family_id FROM (SELECT DISTINCT family FROM core.products) q) f USING (family)
WHERE m.split = 'future' AND m.model = CAST(:model AS text) ORDER BY m.month, f.family_id;
