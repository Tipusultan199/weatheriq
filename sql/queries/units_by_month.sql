-- Units sold per month, for one product family or in total.
SELECT month, sum(units)::bigint AS units
FROM mart.sales_cube
WHERE CAST(:family AS text) = 'Total' OR family = CAST(:family AS text)
GROUP BY month
ORDER BY month
