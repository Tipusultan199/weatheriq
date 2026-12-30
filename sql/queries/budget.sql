-- Budgets exist by month, family and region
SELECT month, sum(net_sales) AS net_sales, sum(gross_profit) AS gross_profit, sum(units)::bigint AS units
FROM core.budget
WHERE month BETWEEN CAST(:start AS date) AND CAST(:end AS date)
  AND (CAST(:family AS text) IS NULL OR family = CAST(:family AS text))
  AND (CAST(:region AS text) IS NULL OR region = CAST(:region AS text))
GROUP BY month ORDER BY month;
