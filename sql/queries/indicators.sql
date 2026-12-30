-- Latest value of every public indicator and the value one year earlier.
SELECT s.series_id, s.name, s.unit, s.source, s.url, s.seasonally_adjusted, s.release_lag_months, s.last_month, m.value, p.value AS year_ago,
       CASE WHEN s.unit = 'percent' THEN m.value - p.value ELSE m.value / nullif(p.value, 0) - 1 END AS change
FROM market.series s
JOIN market.macro m ON m.series_id = s.series_id AND m.month = s.last_month
LEFT JOIN market.macro p ON p.series_id = s.series_id AND p.month = s.last_month - interval '1 year'
ORDER BY s.series_id
