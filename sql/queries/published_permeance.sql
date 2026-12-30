-- Vapor permeance and exposure limit as the manufacturers publish them, highest permeance first.
SELECT brand, product, category, perms::float AS perms, uv_days
FROM market.competitor_specs
WHERE perms IS NOT NULL
ORDER BY perms DESC
