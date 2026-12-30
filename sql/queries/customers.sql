-- Customer profitability with a simple, explainable segment
WITH x AS (
    SELECT customer_id, min(channel) AS channel, min(state) AS state, min(region) AS region,
           sum(net_sales) FILTER (WHERE month >= CAST(:start AS date)) AS net_sales,
           sum(gross_sales) FILTER (WHERE month >= CAST(:start AS date)) AS gross_sales,
           sum(gross_profit) FILTER (WHERE month >= CAST(:start AS date)) AS gross_profit,
           sum(contribution) FILTER (WHERE month >= CAST(:start AS date)) AS contribution,
           sum(trade_discount + volume_discount + promo_discount + special_discount)
               FILTER (WHERE month >= CAST(:start AS date)) AS discounts,
           sum(freight_cost) FILTER (WHERE month >= CAST(:start AS date)) AS freight_cost,
           sum(returns) FILTER (WHERE month >= CAST(:start AS date)) AS returns,
           count(DISTINCT order_id) FILTER (WHERE month >= CAST(:start AS date)) AS orders,
           avg(rush_order::integer) FILTER (WHERE month >= CAST(:start AS date)) AS rush_share,
           max(order_date) AS last_order,
           sum(net_sales) FILTER (WHERE month <= CAST(:end AS date) - interval '1 year') AS prior_net_sales
    FROM mart.sales_line
    WHERE (month BETWEEN CAST(:start AS date) AND CAST(:end AS date)
           OR month BETWEEN CAST(:start AS date) - interval '1 year' AND CAST(:end AS date) - interval '1 year') AND {filter}
    GROUP BY customer_id
), y AS (
    SELECT *, CASE WHEN net_sales > 0 THEN contribution / net_sales END AS margin,
           percent_rank() OVER (ORDER BY net_sales) AS sales_rank,
           sum(contribution) OVER () / sum(net_sales) OVER () AS average_margin
    FROM x WHERE gross_sales IS NOT NULL  -- bought in the period; returns can still make the net sales negative
)
SELECT y.*, c.customer_name, c.customer_type, d.distributor_name,
       CASE WHEN sales_rank >= .8 AND margin >= average_margin - .03 THEN 'Protect and grow'
            WHEN sales_rank >= .8 THEN 'Fix profitability'
            WHEN sales_rank >= .4 AND net_sales > 1.1 * coalesce(prior_net_sales, 0) THEN 'Develop'
            WHEN sales_rank >= .4 THEN 'Maintain'
            ELSE 'Serve at low cost' END AS segment
FROM y JOIN core.customers c USING (customer_id) LEFT JOIN core.distributors d USING (distributor_id)
ORDER BY net_sales DESC;
