SELECT family, region, month, sum(lines)::float8 AS lines, sum(net_sales)::float8 AS net_sales, sum(contribution)::float8 AS contribution
FROM mart.sales_cube GROUP BY family, region, month ORDER BY family, region, month;
