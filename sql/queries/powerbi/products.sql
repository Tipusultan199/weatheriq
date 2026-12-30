-- 50 products. Names and sizes come from public DuPont product pages.
SELECT p.sku_id, p.sku_code, p.product_name, p.product_line, f.family_id, p.unit, p.width_in, p.length_ft, p.coverage_sqft
FROM core.products p
JOIN (SELECT family, dense_rank() OVER (ORDER BY family) AS family_id FROM (SELECT DISTINCT family FROM core.products) q) f USING (family) ORDER BY p.sku_id;
