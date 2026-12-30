-- Order proposal per center and product: forecast over lead time plus one month, plus safety stock, less stock on hand.
-- The family forecast is split by each product's share of family units at each center in the last 12 months.
WITH last AS (SELECT max(month) AS m FROM mart.sales_cube),
share AS (
    SELECT i.dc, i.sku_id, p.family, sum(i.shipped_units)::float8 / sum(sum(i.shipped_units)) OVER (PARTITION BY p.family) AS share
    FROM core.inventory i JOIN core.products p USING (sku_id), last WHERE i.month > m - interval '12 months' GROUP BY i.dc, i.sku_id, p.family
), f AS (
    SELECT family, sum(forecast) FILTER (WHERE horizon = 1) AS next_1, sum(forecast) FILTER (WHERE horizon <= 3) AS next_3,
           sum(forecast) FILTER (WHERE horizon <= 6) AS next_6
    FROM mart.forecast WHERE split = 'future' AND model = CAST(:model AS text) GROUP BY family
)
SELECT v.dc, v.location, v.sku_id, v.sku_code, v.product_name, v.family, v.closing_units, v.lead_time_days, v.safety_stock, v.stock_value,
       f.next_3 / 3 * s.share AS monthly_forecast,
       v.closing_units / nullif(f.next_3 / 3 * s.share, 0) * 30.4 AS days_of_supply, v.expedited_12m,
       greatest(round((f.next_3 / 3 * s.share * (v.lead_time_days / 30.4 + 1) + v.safety_stock - v.closing_units)::numeric), 0) AS order_units,
       CASE WHEN v.closing_units < f.next_3 / 3 * s.share * v.lead_time_days / 30.4 THEN 'Stock-out risk'
            WHEN v.closing_units < f.next_3 / 3 * s.share * v.lead_time_days / 30.4 + v.safety_stock THEN 'Order now'
            WHEN v.closing_units > f.next_3 / 3 * s.share * 3.5 THEN 'Overstock' ELSE 'Healthy' END AS status
FROM mart.inventory_status v JOIN share s USING (dc, sku_id, family) JOIN f USING (family) ORDER BY v.family, v.sku_code, v.dc;
