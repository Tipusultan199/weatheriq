SELECT c.family, c.sku_id, c.region, c.month, sum(c.units)::float8 AS units, sum(c.lines)::float8 AS lines, min(p.list_price)::float8 AS price
FROM mart.sales_cube c JOIN core.price_list p ON p.sku_id = c.sku_id AND p.region = c.region AND p.month = c.month
GROUP BY c.family, c.sku_id, c.region, c.month ORDER BY 1, 2, 3, 4;
