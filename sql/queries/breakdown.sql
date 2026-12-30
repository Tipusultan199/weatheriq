-- Any dimension, this period against the same period last year
WITH x AS (
    SELECT CASE CAST(:by AS text) WHEN 'family' THEN family WHEN 'product_line' THEN product_line WHEN 'sku' THEN sku_code
                WHEN 'region' THEN region WHEN 'state' THEN state WHEN 'channel' THEN channel END AS name,
           month >= CAST(:start AS date) AS now, c.*
    FROM mart.sales_cube c
    WHERE (month BETWEEN CAST(:start AS date) AND CAST(:end AS date)
           OR month BETWEEN CAST(:start AS date) - interval '1 year' AND CAST(:end AS date) - interval '1 year')
      AND {filter}
)
SELECT name, sum(units) FILTER (WHERE now)::bigint AS units, sum(net_sales) FILTER (WHERE now) AS net_sales,
       sum(gross_profit) FILTER (WHERE now) AS gross_profit, sum(contribution) FILTER (WHERE now) AS contribution,
       sum(special_discount) FILTER (WHERE now) AS special_discount, sum(leakage) FILTER (WHERE now) AS leakage,
       sum(gross_sales) FILTER (WHERE now) AS gross_sales, sum(sqft) FILTER (WHERE now) AS sqft,
       sum(net_sales) FILTER (WHERE NOT now) AS prior_net_sales, sum(gross_profit) FILTER (WHERE NOT now) AS prior_gross_profit,
       sum(contribution) FILTER (WHERE NOT now) AS prior_contribution, sum(units) FILTER (WHERE NOT now)::bigint AS prior_units
FROM x GROUP BY name HAVING sum(net_sales) FILTER (WHERE now) IS NOT NULL ORDER BY net_sales DESC;
