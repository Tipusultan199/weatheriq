-- Public retail price per square foot: own product line against the median of other brands in the same category
WITH own AS (
    SELECT product, category, percentile_cont(.5) WITHIN GROUP (ORDER BY usd_per_sqft) AS own_price
    FROM market.retail_prices WHERE brand = 'DuPont' GROUP BY product, category
), other AS (
    SELECT category, percentile_cont(.5) WITHIN GROUP (ORDER BY usd_per_sqft) AS other_price, count(DISTINCT brand) AS brands
    FROM market.retail_prices WHERE brand <> 'DuPont' GROUP BY category
)
SELECT own.product, own.category, own_price, other_price, brands, own_price / nullif(other_price, 0) - 1 AS gap
FROM own LEFT JOIN other USING (category) ORDER BY own.category, own.product;
