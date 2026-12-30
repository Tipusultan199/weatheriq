-- Real permits of the last 12 months, and HomeWrap 9 ft x 150 ft as the reference product (synthetic price and cost)
WITH last AS (SELECT max(month) AS m FROM mart.sales_cube),
p AS (SELECT sum(units_1) AS units_1, sum(units_2to4) AS units_2to4, sum(units_5plus) AS units_5plus
      FROM market.permits, last WHERE month > m - interval '12 months' AND month <= m),
s AS (SELECT sum(net_sales) / sum(gross_sales) AS realization, sum(freight_cost + commission) / sum(net_sales) AS selling_rate,
             sum(contribution) / sum(units) AS unit_contribution
      FROM mart.sales_cube, last WHERE sku_code = 'HW-108-150' AND month > m - interval '12 months'),
l AS (SELECT avg(list_price) AS list_price, avg(unit_cost) AS unit_cost FROM core.price_list JOIN core.products USING (sku_id), last
      WHERE sku_code = 'HW-108-150' AND month = m)
SELECT p.*, s.*, l.* FROM p, s, l;
