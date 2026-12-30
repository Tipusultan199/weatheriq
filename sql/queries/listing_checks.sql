-- Compares every product listing with the item master, the public specification table and the distributor list.
WITH l AS (
    SELECT li.*, regexp_replace(upper(li.sku_code), '[^A-Z0-9]', '', 'g') AS code,
           CASE WHEN width_unit = 'mm' THEN width_value / 25.4 ELSE width_value END AS width_in,
           CASE WHEN length_unit = 'm' THEN length_value * 3.28084 ELSE length_value END AS length_ft
    FROM core.listings li
), master AS (
    SELECT l.*, p.product_line, p.retail_anchor_usd, coalesce(s.perms_method_b, s.perms_method_a) AS spec_perms, s.uv_days AS spec_uv
    FROM l JOIN core.products p USING (sku_code) LEFT JOIN market.product_specs s ON s.product_line = p.product_line
    WHERE l.system = 'ERP item master'
), matched AS (  -- a code that only differs by punctuation or an added letter still finds its master record
    SELECT l.*, m.sku_code AS master_code, m.width_in AS m_width, m.length_ft AS m_length, m.weight_lb AS m_weight, m.spec_perms,
           m.spec_uv, CASE WHEN l.system = 'Retailer feed' THEN m.retail_anchor_usd ELSE m.price_usd END AS m_price, m.warranty AS m_warranty,
           g.sku_code AS legacy_code, g.discontinued_on, g.replaced_by
    FROM l
    LEFT JOIN master m ON m.code = l.code OR m.code || 'A' = l.code
    LEFT JOIN core.legacy_products g ON g.sku_code = l.sku_code
)
SELECT listing_id, system, sku_code, 'Discontinued product listed' AS issue, 'status' AS field, 'High' AS severity,
       'Active' AS found, 'Discontinued on ' || discontinued_on AS expected, 'Remove the listing and point to ' || replaced_by AS action,
       'Channel Marketing' AS owner
FROM matched WHERE legacy_code IS NOT NULL
UNION ALL
SELECT listing_id, system, sku_code, 'Duplicate SKU', 'sku_code', 'High', sku_code, master_code, 'Merge with ' || master_code, 'Product Data'
FROM matched WHERE master_code IS NOT NULL AND sku_code <> master_code
UNION ALL
SELECT listing_id, system, sku_code, 'Inconsistent unit', 'width_value', 'Medium', width_value || ' ' || width_unit, round(m_width, 1) || ' in',
       'Convert to inches', 'Product Data'
FROM matched WHERE sku_code = master_code AND (width_unit <> 'in' OR length_unit <> 'ft')
UNION ALL
SELECT listing_id, system, sku_code, 'Incorrect specification', v.field, 'High', v.found::text, v.expected::text,
       'Correct to the published value', 'Technical Service'
FROM matched CROSS JOIN LATERAL (VALUES
    ('perm_rating', perm_rating, spec_perms), ('weight_lb', weight_lb, m_weight), ('width_value', round(width_in, 1), round(m_width, 1)),
    ('length_value', length_ft, m_length), ('uv_days', uv_days, spec_uv::numeric)) AS v(field, found, expected)
WHERE sku_code = master_code AND abs(v.found - v.expected) > .02 * greatest(abs(v.expected), .01)
UNION ALL
SELECT listing_id, system, sku_code, 'Missing information', v.field, v.severity, NULL, v.expected, 'Fill in from the item master', 'Product Data'
FROM matched CROSS JOIN LATERAL (VALUES
    ('perm_rating', perm_rating::text, spec_perms::text, 'High'), ('weight_lb', weight_lb::text, m_weight::text, 'Medium'),
    ('uv_days', uv_days::text, spec_uv::text, 'Medium'), ('warranty', warranty, m_warranty, 'High'),
    ('image_url', image_url, 'Product image', 'Low')) AS v(field, found, expected, severity)
WHERE sku_code = master_code AND v.found IS NULL AND v.expected IS NOT NULL
UNION ALL
SELECT listing_id, system, sku_code, 'Price inconsistency', 'price_usd', 'High', price_usd::text, m_price::text,
       'Align with the current price list', 'Pricing'
FROM matched WHERE sku_code = master_code AND abs(price_usd / m_price - 1) > .10
UNION ALL
SELECT listing_id, system, sku_code, 'Incorrect distributor listing', 'distributor', 'Medium', distributor, 'A distributor on the current list',
       'Assign a current distributor', 'Sales Operations'
FROM matched WHERE system = 'Distributor portal' AND legacy_code IS NULL
    AND NOT EXISTS (SELECT 1 FROM core.distributors d WHERE d.distributor_name = matched.distributor)
ORDER BY listing_id, field;
