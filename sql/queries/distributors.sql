WITH x AS (
    SELECT distributor_id, sum(net_sales) AS net_sales, sum(gross_sales) AS gross_sales, sum(gross_profit) AS gross_profit,
           sum(contribution) AS contribution, sum(special_discount) AS special_discount, sum(leakage) AS leakage,
           sum(rebate) AS rebate, count(DISTINCT customer_id) AS customers,
           avg((special_discount > 0)::integer) AS special_share
    FROM mart.sales_line
    WHERE distributor_id IS NOT NULL AND month BETWEEN CAST(:start AS date) AND CAST(:end AS date) AND {filter}
    GROUP BY distributor_id
), y AS (
    SELECT *, special_discount / gross_sales AS special_rate, contribution / nullif(net_sales, 0) AS margin FROM x
), m AS (
    SELECT percentile_cont(.5) WITHIN GROUP (ORDER BY special_rate) AS median_rate FROM y
)
SELECT y.*, d.distributor_name, d.state, s.region, d.agreement_tier, m.median_rate,
       greatest(special_rate - m.median_rate, 0) * gross_sales AS excess_discount,
       special_rate > 3 * m.median_rate AND special_rate > .015 AS flagged
FROM y CROSS JOIN m JOIN core.distributors d USING (distributor_id) JOIN market.states s ON s.state = d.state
ORDER BY leakage DESC;
