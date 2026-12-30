-- Two periods at the level where price and mix are measured: product x channel x region
SELECT sku_code, family, channel, region, month >= CAST(:start AS date) AS now, {measures}
FROM mart.sales_cube
WHERE (month BETWEEN CAST(:start AS date) AND CAST(:end AS date)
       OR month BETWEEN CAST(:prior_start AS date) AND CAST(:prior_end AS date)) AND {filter}
GROUP BY sku_code, family, channel, region, month >= CAST(:start AS date);
