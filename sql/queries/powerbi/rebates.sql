-- Rebate statements by partner and quarter
SELECT quarter_start, partner_type || lpad(partner_id::text, CASE partner_type WHEN 'D' THEN 3 ELSE 4 END, '0') AS partner_id,
       agreement_tier, earned_tier, status, eligible_sales, accrued, earned, paid
FROM core.rebates ORDER BY quarter_start, 2;
