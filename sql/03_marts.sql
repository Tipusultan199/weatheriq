-- One definition of every metric. Sign convention: discounts, costs and returns are positive numbers that are subtracted.
--   invoiced sales = gross sales - trade - volume - promotion - special discounts
--   net sales      = invoiced sales - rebates - cash discounts - returns (booked on the original order line)
--   gross profit   = net sales - cost of goods (material, conversion, overhead)
--   contribution   = gross profit - freight - commission
--   leakage        = special discount without an approval code, or the part above the channel limit
CREATE MATERIALIZED VIEW mart.sales_line AS
SELECT l.line_id, l.order_id, l.order_date, date_trunc('month', l.order_date)::date AS month,
       l.customer_id, l.distributor_id, l.sku_id, p.sku_code, p.family, p.product_line, l.channel_id, ch.channel_name AS channel,
       c.state, s.region, s.division, l.dc, l.quantity AS units, l.quantity * p.coverage_sqft AS sqft,
       l.gross_sales, l.trade_discount, l.volume_discount, l.promo_discount, l.special_discount,
       CASE WHEN l.approval_code IS NULL THEN l.special_discount
            ELSE greatest(l.special_discount - round(d.special_limit * l.gross_sales, 2), 0) END AS leakage,
       l.invoiced_sales, l.rebate, l.cash_discount, coalesce(r.credit, 0) AS returns,
       l.invoiced_sales - l.rebate - l.cash_discount - coalesce(r.credit, 0) AS net_sales,
       l.material_cost, l.conversion_cost, l.overhead_cost,
       l.material_cost + l.conversion_cost + l.overhead_cost AS cogs,
       l.invoiced_sales - l.rebate - l.cash_discount - coalesce(r.credit, 0)
           - l.material_cost - l.conversion_cost - l.overhead_cost AS gross_profit,
       l.freight_cost, l.commission,
       l.invoiced_sales - l.rebate - l.cash_discount - coalesce(r.credit, 0)
           - l.material_cost - l.conversion_cost - l.overhead_cost - l.freight_cost - l.commission AS contribution,
       l.rush_order
FROM core.order_lines l
JOIN core.products p USING (sku_id)
JOIN core.customers c USING (customer_id)
JOIN core.channels ch ON ch.channel_id = l.channel_id
JOIN core.discount_policy d ON d.channel_id = l.channel_id
JOIN market.states s ON s.state = c.state
LEFT JOIN core.returns r ON r.line_id = l.line_id;
CREATE UNIQUE INDEX ON mart.sales_line (line_id);
CREATE INDEX ON mart.sales_line (month);
CREATE INDEX ON mart.sales_line (customer_id, month);
CREATE INDEX ON mart.sales_line (sku_id, month);

-- Same metrics by month, product, state and channel: small enough for every dashboard page and for Excel and Power BI
CREATE MATERIALIZED VIEW mart.sales_cube AS
SELECT month, sku_id, sku_code, family, product_line, channel, state, region,
       count(*)::integer AS lines, count(DISTINCT order_id)::integer AS orders, sum(units)::bigint AS units, sum(sqft) AS sqft,
       sum(gross_sales) AS gross_sales, sum(trade_discount) AS trade_discount, sum(volume_discount) AS volume_discount,
       sum(promo_discount) AS promo_discount, sum(special_discount) AS special_discount, sum(leakage) AS leakage,
       sum(invoiced_sales) AS invoiced_sales, sum(rebate) AS rebate, sum(cash_discount) AS cash_discount,
       sum(returns) AS returns, sum(net_sales) AS net_sales, sum(material_cost) AS material_cost,
       sum(conversion_cost) AS conversion_cost, sum(overhead_cost) AS overhead_cost, sum(cogs) AS cogs,
       sum(gross_profit) AS gross_profit, sum(freight_cost) AS freight_cost, sum(commission) AS commission,
       sum(contribution) AS contribution
FROM mart.sales_line
GROUP BY month, sku_id, sku_code, family, product_line, channel, state, region;
CREATE INDEX ON mart.sales_cube (month);

CREATE VIEW mart.inventory_status AS
WITH recent AS (
    SELECT dc, sku_id, avg(shipped_units) FILTER (WHERE month > (SELECT max(month) FROM core.inventory) - interval '3 months') AS avg_3m,
           stddev_samp(shipped_units) FILTER (WHERE month > (SELECT max(month) FROM core.inventory) - interval '12 months') AS sd_12m,
           sum(expedited_units) FILTER (WHERE month > (SELECT max(month) FROM core.inventory) - interval '12 months') AS expedited_12m
    FROM core.inventory GROUP BY dc, sku_id
)
SELECT i.month, i.dc, dcs.location, i.sku_id, p.sku_code, p.product_name, p.family, i.closing_units, i.lead_time_days,
       r.avg_3m, r.sd_12m, r.expedited_12m,
       round(i.closing_units / nullif(r.avg_3m, 0) * 30.4, 0) AS days_of_supply,
       round(1.65 * r.sd_12m * sqrt(i.lead_time_days / 30.4), 0) AS safety_stock,
       round(r.avg_3m * i.lead_time_days / 30.4 + 1.65 * r.sd_12m * sqrt(i.lead_time_days / 30.4), 0) AS reorder_point,
       round(i.closing_units * pl.unit_cost, 0) AS stock_value
FROM core.inventory i
JOIN recent r USING (dc, sku_id)
JOIN core.products p USING (sku_id)
JOIN core.distribution_centers dcs USING (dc)
JOIN (SELECT sku_id, avg(unit_cost) AS unit_cost FROM core.price_list
      WHERE month = (SELECT max(month) FROM core.price_list) GROUP BY sku_id) pl USING (sku_id)
WHERE i.month = (SELECT max(month) FROM core.inventory);
