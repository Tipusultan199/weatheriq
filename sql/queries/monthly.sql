SELECT month, {measures}
FROM mart.sales_cube
WHERE month BETWEEN CAST(:start AS date) AND CAST(:end AS date) AND {filter}
GROUP BY month ORDER BY month;
