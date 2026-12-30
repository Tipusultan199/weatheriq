-- Rebate partners: distributors and direct accounts
SELECT 'D' || lpad(d.distributor_id::text, 3, '0') AS partner_id, d.distributor_name AS partner, 'Distributor' AS partner_type, d.state FROM core.distributors d
WHERE EXISTS (SELECT 1 FROM core.rebates r WHERE r.partner_type = 'D' AND r.partner_id = d.distributor_id)
UNION ALL
SELECT 'C' || lpad(c.customer_id::text, 4, '0'), c.customer_name, 'Direct account', c.state FROM core.customers c
WHERE EXISTS (SELECT 1 FROM core.rebates r WHERE r.partner_type = 'C' AND r.partner_id = c.customer_id)
ORDER BY 1;
