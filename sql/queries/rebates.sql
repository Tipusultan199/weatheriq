-- Rebate statements by partner for the chosen quarters
SELECT r.partner_type, r.partner_id, coalesce(d.distributor_name, c.customer_name) AS partner, r.agreement_tier,
       (array_agg(r.earned_tier ORDER BY r.quarter_start DESC))[1] AS earned_tier,
       sum(r.eligible_sales) AS eligible_sales, sum(r.accrued) AS accrued, sum(r.earned) AS earned, sum(r.paid) AS paid,
       sum(greatest(r.paid - r.earned, 0)) FILTER (WHERE r.status = 'Paid') AS overpaid,
       sum(r.accrued - r.earned) AS over_accrued,
       sum(r.earned) FILTER (WHERE r.status = 'Open') AS open_earned
FROM core.rebates r
LEFT JOIN core.distributors d ON r.partner_type = 'D' AND d.distributor_id = r.partner_id
LEFT JOIN core.customers c ON r.partner_type = 'C' AND c.customer_id = r.partner_id
WHERE r.quarter_start BETWEEN CAST(:start AS date) AND CAST(:end AS date)
GROUP BY 1, 2, 3, 4 ORDER BY accrued DESC;
