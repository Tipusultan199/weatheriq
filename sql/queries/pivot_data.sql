-- Sales by month, family, channel and region for the Excel PivotTables and the Power BI data model
SELECT month, family, channel, region, sum(units) AS units, sum(gross_sales) AS gross_sales,
       sum(gross_sales - invoiced_sales) AS discounts, sum(rebate + cash_discount) AS rebates, sum(returns) AS returns, sum(net_sales) AS net_sales,
       sum(gross_profit) AS gross_profit, sum(contribution) AS contribution
FROM mart.sales_cube GROUP BY month, family, channel, region ORDER BY month, family, channel, region;
