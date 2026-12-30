-- The same forecast for all products together. Its interval is narrower than the sum of the family intervals.
SELECT month, round(forecast::numeric) AS units, round(lo80::numeric) AS low_80, round(hi80::numeric) AS high_80, round(lo95::numeric) AS low_95, round(hi95::numeric) AS high_95
FROM mart.forecast WHERE split = 'future' AND model = CAST(:model AS text) AND family = 'Total' ORDER BY month;
