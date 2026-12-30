-- Distributor sales and rebates in the last four closed quarters and the four before, for the rebate program simulator
WITH last AS (SELECT max(quarter_start) AS q FROM core.rebates WHERE status = 'Paid')
SELECT d.distributor_id, d.distributor_name AS partner, d.state, r.agreement_tier,
       sum(r.eligible_sales) FILTER (WHERE r.quarter_start > last.q - interval '12 months') AS sales,
       coalesce(sum(r.eligible_sales) FILTER (WHERE r.quarter_start <= last.q - interval '12 months'), 0) AS prior_sales,
       sum(r.earned) FILTER (WHERE r.quarter_start > last.q - interval '12 months') AS earned
FROM core.rebates r JOIN core.distributors d ON d.distributor_id = r.partner_id CROSS JOIN last
WHERE r.partner_type = 'D' AND r.quarter_start > last.q - interval '24 months' AND r.quarter_start <= last.q
GROUP BY 1, 2, 3, 4 HAVING sum(r.eligible_sales) FILTER (WHERE r.quarter_start > last.q - interval '12 months') > 0 ORDER BY sales DESC;
