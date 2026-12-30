-- Monthly ratios that should be stable. weight = the dollars behind the ratio, used for the impact estimate.
SELECT 'Returns' AS area, p.sku_code || ' from ' || dc.location AS item, month, 'Returned order lines, % of all lines' AS measure,
       avg((returns > 0)::integer)::float8 AS value, sum(invoiced_sales)::float8 AS weight, count(*)::integer AS lines
FROM mart.sales_line s JOIN core.products p USING (sku_id) JOIN core.distribution_centers dc USING (dc)
WHERE month > (SELECT max(month) FROM mart.sales_cube) - interval '24 months'
GROUP BY p.sku_code, dc.location, month
UNION ALL
SELECT 'Discounts', d.distributor_name, month, 'Special discount, % of list sales', (sum(special_discount) / sum(gross_sales))::float8, sum(gross_sales)::float8, count(*)::integer
FROM mart.sales_line s JOIN core.distributors d USING (distributor_id)
WHERE month > (SELECT max(month) FROM mart.sales_cube) - interval '24 months'
GROUP BY d.distributor_name, month
UNION ALL
SELECT 'Material cost', family, month, 'Material cost, % of list sales', (sum(material_cost) / sum(gross_sales))::float8, sum(gross_sales)::float8, sum(lines)::integer
FROM mart.sales_cube WHERE month > (SELECT max(month) FROM mart.sales_cube) - interval '24 months' GROUP BY family, month
UNION ALL
SELECT 'Freight', region, month, 'Freight, % of net sales', (sum(freight_cost) / sum(net_sales))::float8, sum(net_sales)::float8, sum(lines)::integer
FROM mart.sales_cube WHERE month > (SELECT max(month) FROM mart.sales_cube) - interval '24 months' GROUP BY region, month
ORDER BY 1, 2, 3;
