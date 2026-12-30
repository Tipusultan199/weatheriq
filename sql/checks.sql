-- Every check returns: area, check_name, passed, detail. The pipeline stops when one fails.
SELECT 'Volume' AS area, 'Order lines, products, customers, distributors and channels have the planned size' AS check_name,
       o.n = CAST(:lines AS integer) AND p.n = 50 AND c.n = 2000 AND d.n = 150 AND ch.n = 5 AS passed,
       format('%s lines, %s products, %s customers, %s distributors, %s channels', to_char(o.n, 'FM999,999,999'), p.n, to_char(c.n, 'FM999,999'), d.n, ch.n) AS detail
FROM (SELECT count(*) n FROM core.order_lines) o, (SELECT count(*) n FROM core.products) p, (SELECT count(*) n FROM core.customers) c,
     (SELECT count(*) n FROM core.distributors) d, (SELECT count(*) n FROM core.channels) ch
UNION ALL
SELECT 'Volume', 'All 50 states buy and all 50 products sell in the last 12 months', s = 50 AND k = 50, format('%s states, %s products', s, k)
FROM (SELECT count(DISTINCT state) s, count(DISTINCT sku_id) k FROM mart.sales_cube
      WHERE month > (SELECT max(month) FROM mart.sales_cube) - interval '12 months') x
UNION ALL
SELECT 'Duplicates', 'No product appears twice in one order', count(*) = 0, format('%s duplicates', count(*))
FROM (SELECT 1 FROM core.order_lines GROUP BY order_id, sku_id HAVING count(*) > 1) x
UNION ALL
SELECT 'Joins', 'The sales mart has exactly one row per order line', a.n = b.n AND b.n = b.d, format('%s lines, %s mart rows', to_char(a.n, 'FM999,999,999'), to_char(b.n, 'FM999,999,999'))
FROM (SELECT count(*) n FROM core.order_lines) a, (SELECT count(*) n, count(DISTINCT line_id) d FROM mart.sales_line) b
UNION ALL
SELECT 'Formulas', 'List price x quantity = gross sales on every line', count(*) = 0, format('%s lines differ', count(*))
FROM core.order_lines WHERE round(list_price * quantity, 2) <> gross_sales
UNION ALL
SELECT 'Formulas', 'Gross sales less discounts = invoiced sales on every line', count(*) = 0, format('%s lines differ', count(*))
FROM core.order_lines WHERE gross_sales - trade_discount - volume_discount - promo_discount - special_discount <> invoiced_sales
UNION ALL
SELECT 'Reconciliation', 'Net sales in the dashboard cube = net sales built from the source tables', a.v = b.v,
       format('cube %s, source %s', to_char(a.v, 'FM999,999,999,990.00'), to_char(b.v, 'FM999,999,999,990.00'))
FROM (SELECT sum(net_sales) v FROM mart.sales_cube) a,
     (SELECT (SELECT sum(invoiced_sales - rebate - cash_discount) FROM core.order_lines) - (SELECT sum(credit) FROM core.returns) AS v) b
UNION ALL
SELECT 'Reconciliation', 'Contribution in the cube = contribution built from the source tables', a.v = b.v,
       format('cube %s, source %s', to_char(a.v, 'FM999,999,999,990.00'), to_char(b.v, 'FM999,999,999,990.00'))
FROM (SELECT sum(contribution) v FROM mart.sales_cube) a,
     (SELECT (SELECT sum(invoiced_sales - rebate - cash_discount - material_cost - conversion_cost - overhead_cost - freight_cost - commission)
              FROM core.order_lines) - (SELECT sum(credit) FROM core.returns) AS v) b
UNION ALL
SELECT 'Reconciliation', 'Rebates accrued on orders = rebate statements, for every partner and quarter', count(*) = 0, format('%s statements differ', count(*))
FROM (SELECT coalesce(distributor_id, customer_id) AS partner_id, CASE WHEN distributor_id IS NULL THEN 'C' ELSE 'D' END AS partner_type,
             date_trunc('quarter', order_date)::date AS quarter_start, sum(rebate) AS v
      FROM core.order_lines GROUP BY 1, 2, 3 HAVING sum(rebate) > 0) a
FULL JOIN core.rebates r USING (partner_type, partner_id, quarter_start) WHERE a.v IS DISTINCT FROM r.accrued
UNION ALL
SELECT 'Reconciliation', 'Units shipped from stock = units sold, by month, center and product', count(*) = 0, format('%s combinations differ', count(*))
FROM (SELECT date_trunc('month', order_date)::date AS month, dc, sku_id, sum(quantity) AS v FROM core.order_lines GROUP BY 1, 2, 3) a
FULL JOIN core.inventory i USING (month, dc, sku_id) WHERE coalesce(a.v, 0) <> coalesce(i.shipped_units, 0)
UNION ALL
SELECT 'Inventory', 'Opening + received - shipped = closing, and closing = next opening', count(*) = 0, format('%s rows differ', count(*))
FROM (SELECT opening_units + received_units + expedited_units - shipped_units <> closing_units AS flow,
             closing_units <> lead(opening_units) OVER (PARTITION BY dc, sku_id ORDER BY month) AS chain FROM core.inventory) x
WHERE flow OR coalesce(chain, false)
UNION ALL
SELECT 'Returns', 'No return is larger than its order line or dated before it', count(*) = 0, format('%s returns fail', count(*))
FROM core.returns r JOIN core.order_lines l USING (line_id)
WHERE r.quantity > l.quantity OR r.credit > l.invoiced_sales OR r.return_date < l.order_date
UNION ALL
SELECT 'Customers', 'Distributors serve dealer, wholesale and online orders only', count(*) = 0, format('%s lines fail', count(*))
FROM core.order_lines WHERE (channel_id IN (3, 4)) <> (distributor_id IS NULL)
UNION ALL
SELECT 'Prices', 'The price list covers every product, region and month', count(*) = 50 * 4 * count(DISTINCT month), format('%s prices', to_char(count(*), 'FM999,999')) FROM core.price_list
UNION ALL
SELECT 'Budget', 'The budget covers every family, region and month', count(*) = 7 * 4 * count(DISTINCT month), format('%s budget rows', to_char(count(*), 'FM999,999')) FROM core.budget
UNION ALL
SELECT 'Public data', 'Building permits cover 50 states in every month since January 2019', bool_and(n = 50) AND count(*) = CAST(:permit_months AS integer),
       format('%s months, last %s', count(*), to_char(max(month), 'FMMonth YYYY')) FROM (SELECT month, count(*) n FROM market.permits GROUP BY month) x
UNION ALL
SELECT 'Public data', 'Every public series has values within the last four months of the data', count(*) FILTER (WHERE m < last - interval '4 months') = 0,
       format('%s series, oldest last value %s', count(*), to_char(min(m), 'FMMonth YYYY'))
FROM (SELECT series_id, max(month) m FROM market.macro GROUP BY series_id) x, (SELECT max(month) AS last FROM market.permits) y
UNION ALL
SELECT 'Public data', 'Product specifications, prices and findings all carry a source link', count(*) = 0, format('%s rows without a link', count(*))
FROM (SELECT spec_url AS u FROM market.product_specs UNION ALL SELECT spec_url FROM market.competitor_specs UNION ALL SELECT url FROM market.retail_prices
      UNION ALL SELECT page_url FROM market.page_findings) x WHERE u IS NULL OR u NOT LIKE 'http%'
UNION ALL
SELECT 'Margins', 'Gross margin of every family and year is between 10% and 60%', count(*) = 0, format('%s outside', count(*))
FROM (SELECT sum(gross_profit) / sum(net_sales) AS m FROM mart.sales_cube GROUP BY family, date_part('year', month)) x WHERE m NOT BETWEEN .10 AND .60;
