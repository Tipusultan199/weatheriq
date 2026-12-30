-- Sales by month, product, region and channel. The amounts add up; every ratio is a measure in Power BI.
SELECT s.month, s.sku_id, r.region_id, c.channel_id, sum(s.units)::bigint AS units, sum(s.gross_sales) AS list_sales,
       sum(s.trade_discount) AS trade_discount, sum(s.volume_discount) AS volume_discount, sum(s.promo_discount) AS promotions,
       sum(s.special_discount) AS special_discount, sum(s.leakage) AS unapproved_discount, sum(s.rebate) AS rebates,
       sum(s.cash_discount) AS cash_discounts, sum(s.returns) AS returns, sum(s.material_cost) AS material_cost,
       sum(s.conversion_cost) AS conversion_cost, sum(s.overhead_cost) AS plant_overhead, sum(s.freight_cost) AS freight, sum(s.commission) AS commission
FROM mart.sales_cube s
JOIN core.channels c ON c.channel_name = s.channel
JOIN (SELECT region, dense_rank() OVER (ORDER BY region) AS region_id FROM (SELECT DISTINCT region FROM market.states) q) r USING (region)
GROUP BY s.month, s.sku_id, r.region_id, c.channel_id ORDER BY s.month, s.sku_id, r.region_id, c.channel_id;
