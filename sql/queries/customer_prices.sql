-- Price position of each customer against peers: same channel and similar purchase volume, last 12 months
WITH last AS (SELECT max(month) AS m FROM mart.sales_cube),
x AS (
    SELECT customer_id, min(channel) AS channel, min(state) AS state, sum(units) AS units, sum(gross_sales) AS gross_sales, sum(net_sales) AS net_sales,
           sum(commission) AS commission, sum(contribution) AS contribution, 1 - sum(invoiced_sales - rebate - cash_discount) / sum(gross_sales) AS discount_rate,
           sum(freight_cost) / nullif(sum(net_sales), 0) AS freight_rate, sum(returns) / nullif(sum(invoiced_sales), 0) AS return_rate,
           avg(rush_order::integer) AS rush_share, mode() WITHIN GROUP (ORDER BY family) AS main_family
    FROM mart.sales_line, last WHERE month > last.m - interval '12 months' GROUP BY customer_id HAVING sum(net_sales) > 0
), y AS (
    SELECT *, ntile(4) OVER (PARTITION BY channel ORDER BY gross_sales) AS size_band FROM x
), peers AS (
    SELECT channel, size_band, percentile_cont(.5) WITHIN GROUP (ORDER BY discount_rate) AS peer_discount,
           percentile_cont(.5) WITHIN GROUP (ORDER BY freight_rate) AS peer_freight, count(*) AS peer_count
    FROM y GROUP BY channel, size_band
)
SELECT y.*, c.customer_name, peers.peer_discount, peers.peer_freight, peers.peer_count
FROM y JOIN peers USING (channel, size_band) JOIN core.customers c USING (customer_id) ORDER BY net_sales DESC;
