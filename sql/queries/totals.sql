-- One row of measures for a period
SELECT {measures}, sum(lines)::bigint AS lines, sum(orders)::bigint AS orders
FROM mart.sales_cube
WHERE month BETWEEN CAST(:start AS date) AND CAST(:end AS date) AND {filter};
