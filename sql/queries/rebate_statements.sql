-- Rebate statements per partner and quarter: the last four closed quarters and the open one
WITH last AS (SELECT max(quarter_start) AS q FROM core.rebates WHERE status = 'Paid')
SELECT r.quarter_start, coalesce(d.distributor_name, c.customer_name) AS partner, CASE r.partner_type WHEN 'D' THEN 'Distributor' ELSE 'Direct account' END AS partner_type,
       r.agreement_tier, r.earned_tier, r.eligible_sales, r.accrued, r.earned, r.paid, r.status
FROM core.rebates r CROSS JOIN last
LEFT JOIN core.distributors d ON r.partner_type = 'D' AND d.distributor_id = r.partner_id
LEFT JOIN core.customers c ON r.partner_type = 'C' AND c.customer_id = r.partner_id
WHERE r.quarter_start > last.q - interval '12 months' ORDER BY r.quarter_start DESC, r.eligible_sales DESC;
