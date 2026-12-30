-- Last 12 months per product, today's list price and how far each product has moved with its family in three years
WITH last AS (SELECT max(month) AS m FROM mart.sales_cube),
s AS (
    SELECT sku_id, sum(units) AS units, sum(net_sales) AS net_sales, sum(commission) AS commission, sum(contribution) AS contribution
    FROM mart.sales_cube, last WHERE month > last.m - interval '12 months' GROUP BY sku_id
), p AS (
    SELECT sku_id, avg(list_price) FILTER (WHERE month = last.m) AS list_price,
           ln(avg(list_price) FILTER (WHERE month = last.m) / avg(list_price) FILTER (WHERE month = last.m - interval '36 months')) AS move
    FROM core.price_list, last GROUP BY sku_id
)
SELECT pr.sku_code, pr.product_name, pr.family, pr.product_line, s.*, p.list_price,
       p.move - avg(p.move) OVER (PARTITION BY pr.family) AS move_vs_family
FROM s JOIN p ON p.sku_id = s.sku_id JOIN core.products pr ON pr.sku_id = s.sku_id ORDER BY pr.sku_id;
