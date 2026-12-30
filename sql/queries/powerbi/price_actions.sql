-- Recommended price changes with the expected effect of one year
SELECT sku_id, decision, reason, round(list_price::numeric, 2) AS list_price, round(change_pct::numeric, 4) AS price_change, round(new_price::numeric, 2) AS new_price,
       round(sales_effect::numeric, 2) AS sales_effect, round(contribution_effect::numeric, 2) AS contribution_effect,
       round(effect_low::numeric, 2) AS effect_low, round(effect_high::numeric, 2) AS effect_high
FROM mart.price_actions ORDER BY sku_id;
