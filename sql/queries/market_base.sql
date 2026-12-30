-- Real construction activity next to synthetic sales, by state
WITH last AS (SELECT max(month) AS m FROM market.permits),
p AS (
    SELECT state, sum(units_1 + units_2to4 + units_5plus) FILTER (WHERE month > m - interval '12 months') AS permits_12m,
           sum(units_1 + units_2to4 + units_5plus) FILTER (WHERE month <= m - interval '12 months') AS permits_prior_12m,
           sum(units_1 + .55 * units_2to4 + .35 * units_5plus) FILTER (WHERE month > m - interval '12 months') AS equivalents,
           sum(units_1) FILTER (WHERE month > m - interval '12 months') AS single_family,
           sum(value_total_kusd) FILTER (WHERE month > m - interval '12 months') / 1000.0 AS value_12m_musd
    FROM market.permits, last WHERE month > m - interval '24 months' GROUP BY state
), s AS (
    SELECT state, sum(net_sales) FILTER (WHERE month > m - interval '12 months') AS net_sales_12m,
           sum(net_sales) FILTER (WHERE month <= m - interval '12 months') AS net_sales_prior,
           sum(contribution) FILTER (WHERE month > m - interval '12 months') AS contribution_12m
    FROM mart.sales_cube, last WHERE month > m - interval '24 months' GROUP BY state
), d AS (SELECT state, count(*) AS distributors FROM core.distributors GROUP BY state)
SELECT st.*, p.permits_12m, p.permits_prior_12m, p.equivalents, p.single_family, p.value_12m_musd,
       coalesce(s.net_sales_12m, 0) AS net_sales_12m, s.net_sales_prior, s.contribution_12m, coalesce(d.distributors, 0) AS distributors
FROM market.states st JOIN p USING (state) LEFT JOIN s USING (state) LEFT JOIN d USING (state) ORDER BY state;
