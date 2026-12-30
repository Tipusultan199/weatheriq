-- Public shelf prices per square foot by product: lowest, middle and highest listing, next to the published specifications.
SELECT p.brand, p.product, p.category, count(*)::integer AS listings, min(p.usd_per_sqft)::float AS low,
       percentile_cont(.5) WITHIN GROUP (ORDER BY p.usd_per_sqft) AS median, max(p.usd_per_sqft)::float AS high,
       max(s.perms)::float AS perms, max(s.uv_days)::integer AS uv_days, max(s.water_resistance_cm)::float AS water_cm
FROM market.retail_prices p
LEFT JOIN market.competitor_specs s ON s.brand = p.brand AND s.product = p.product
GROUP BY p.brand, p.product, p.category
ORDER BY p.category, median
