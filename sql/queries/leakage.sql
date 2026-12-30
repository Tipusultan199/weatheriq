SELECT month, sum(special_discount) AS special_discount, sum(leakage) AS leakage, sum(gross_sales) AS gross_sales
FROM mart.sales_cube
WHERE month BETWEEN CAST(:start AS date) AND CAST(:end AS date) AND {filter}
GROUP BY month ORDER BY month;
