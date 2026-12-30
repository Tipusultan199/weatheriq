WITH s AS (
    SELECT sku_id, sum(units) FILTER (WHERE month >= CAST(:start AS date)) AS units,
           sum(net_sales) FILTER (WHERE month >= CAST(:start AS date)) AS net_sales,
           sum(gross_profit) FILTER (WHERE month >= CAST(:start AS date)) AS gross_profit,
           sum(contribution) FILTER (WHERE month >= CAST(:start AS date)) AS contribution,
           sum(returns) FILTER (WHERE month >= CAST(:start AS date)) AS returns,
           sum(net_sales) FILTER (WHERE month <= CAST(:end AS date) - interval '1 year') AS prior_net_sales
    FROM mart.sales_cube
    WHERE (month BETWEEN CAST(:start AS date) AND CAST(:end AS date)
           OR month BETWEEN CAST(:start AS date) - interval '1 year' AND CAST(:end AS date) - interval '1 year') AND {filter}
    GROUP BY sku_id
), price AS (
    SELECT sku_id, avg(list_price) AS list_price, avg(unit_cost) AS unit_cost FROM core.price_list
    WHERE month = CAST(:end AS date) GROUP BY sku_id
), stock AS (
    SELECT sku_id, sum(closing_units) AS closing_units, sum(stock_value) AS stock_value,
           round(sum(closing_units) / nullif(sum(avg_3m), 0) * 30.4, 0) AS days_of_supply,
           count(*) FILTER (WHERE closing_units < reorder_point) AS centers_below_reorder
    FROM mart.inventory_status GROUP BY sku_id
)
SELECT p.sku_id, p.sku_code, p.product_name, p.product_line, p.family, p.width_in, p.length_ft, p.coverage_sqft,
       p.retail_anchor_usd, p.price_basis, p.spec_url, s.units, s.net_sales, s.gross_profit, s.contribution, s.returns, s.prior_net_sales,
       price.list_price, price.unit_cost, stock.closing_units, stock.stock_value, stock.days_of_supply, stock.centers_below_reorder,
       sum(s.net_sales) OVER (ORDER BY s.net_sales DESC) / nullif(sum(s.net_sales) OVER (), 0) AS cumulative_share
FROM s JOIN core.products p USING (sku_id) JOIN price USING (sku_id) LEFT JOIN stock USING (sku_id)
WHERE s.net_sales IS NOT NULL ORDER BY s.net_sales DESC;
