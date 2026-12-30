sum(units)::bigint AS units, sum(sqft) AS sqft, sum(gross_sales) AS gross_sales, sum(trade_discount) AS trade_discount,
sum(volume_discount) AS volume_discount, sum(promo_discount) AS promo_discount, sum(special_discount) AS special_discount,
sum(leakage) AS leakage, sum(invoiced_sales) AS invoiced_sales, sum(rebate) AS rebate, sum(cash_discount) AS cash_discount,
sum(returns) AS returns, sum(net_sales) AS net_sales, sum(material_cost) AS material_cost,
sum(conversion_cost) AS conversion_cost, sum(overhead_cost) AS overhead_cost, sum(cogs) AS cogs,
sum(gross_profit) AS gross_profit, sum(freight_cost) AS freight_cost, sum(commission) AS commission,
sum(contribution) AS contribution
