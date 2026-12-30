-- Results of the analysis and forecasting steps, written by `python -m weatheriq analyze` and `forecast`.
DROP TABLE IF EXISTS mart.elasticity, mart.price_actions, mart.campaign_results, mart.market_scores, mart.anomalies CASCADE;
CREATE TABLE mart.elasticity (
    family text PRIMARY KEY, estimate double precision NOT NULL, std_error double precision NOT NULL,
    ci_low double precision NOT NULL, ci_high double precision NOT NULL, naive_estimate double precision NOT NULL,
    observations integer NOT NULL, method text NOT NULL
);
CREATE TABLE mart.price_actions (
    sku_id smallint PRIMARY KEY, sku_code text, product_name text, family text, list_price double precision,
    change_pct double precision, new_price double precision, elasticity double precision, market_gap_pct double precision,
    contribution_margin double precision, contribution_now double precision, sales_effect double precision,
    contribution_effect double precision, effect_low double precision, effect_high double precision,
    decision text NOT NULL, reason text NOT NULL
);
CREATE TABLE mart.campaign_results (
    campaign_id smallint PRIMARY KEY, baseline_sales double precision, actual_sales double precision,
    uplift double precision, std_error double precision, incremental_sales double precision,
    incremental_profit double precision, profit_low double precision, profit_high double precision,
    spend double precision, roi double precision, verdict text NOT NULL
);
CREATE TABLE mart.market_scores (
    state char(2) PRIMARY KEY, state_name text, region text, division text, population integer,
    permits_12m integer, permits_prior_12m integer, permit_growth double precision, permits_per_1000 double precision,
    value_12m_musd double precision, single_family_share double precision, precip_in double precision,
    net_sales_12m double precision, sales_growth double precision, sales_per_permit double precision,
    penetration_index double precision, distributors integer, permits_per_distributor double precision,
    size_score double precision, growth_score double precision, intensity_score double precision, weather_score double precision,
    gap_score double precision, access_score double precision,
    attractiveness double precision, opportunity double precision, score double precision, rank smallint,
    headroom_usd double precision, position text NOT NULL
);
CREATE TABLE mart.anomalies (
    anomaly_id smallint PRIMARY KEY, month date NOT NULL, area text NOT NULL, item text NOT NULL, measure text NOT NULL,
    value double precision NOT NULL, usual double precision NOT NULL, z double precision NOT NULL,
    impact_usd double precision, message text NOT NULL
);

COMMENT ON TABLE mart.elasticity IS 'Price elasticity by product family: percent change in units for one percent change in net price.';
COMMENT ON COLUMN mart.elasticity.family IS 'Product family';
COMMENT ON COLUMN mart.elasticity.estimate IS 'Estimate of the panel regression';
COMMENT ON COLUMN mart.elasticity.std_error IS 'Standard error, robust to unequal variances';
COMMENT ON COLUMN mart.elasticity.ci_low IS 'Lower end of the 95% range';
COMMENT ON COLUMN mart.elasticity.ci_high IS 'Upper end of the 95% range';
COMMENT ON COLUMN mart.elasticity.naive_estimate IS 'Simple line through price and units, for comparison';
COMMENT ON COLUMN mart.elasticity.observations IS 'Rows in the regression';
COMMENT ON COLUMN mart.elasticity.method IS 'Method in words';
COMMENT ON TABLE mart.price_actions IS 'Price recommendation for each product.';
COMMENT ON COLUMN mart.price_actions.sku_id IS 'Product';
COMMENT ON COLUMN mart.price_actions.sku_code IS 'Item code';
COMMENT ON COLUMN mart.price_actions.product_name IS 'Product name';
COMMENT ON COLUMN mart.price_actions.family IS 'Product family';
COMMENT ON COLUMN mart.price_actions.list_price IS 'List price today, mean of the regions, USD';
COMMENT ON COLUMN mart.price_actions.change_pct IS 'Recommended price change as a fraction';
COMMENT ON COLUMN mart.price_actions.new_price IS 'Recommended list price, USD';
COMMENT ON COLUMN mart.price_actions.elasticity IS 'Elasticity used, from mart.elasticity';
COMMENT ON COLUMN mart.price_actions.market_gap_pct IS 'Our public shelf price against comparable products, as a fraction; empty without a comparison';
COMMENT ON COLUMN mart.price_actions.contribution_margin IS 'Contribution as a share of net sales, last 12 months';
COMMENT ON COLUMN mart.price_actions.contribution_now IS 'Contribution of the last 12 months, USD';
COMMENT ON COLUMN mart.price_actions.sales_effect IS 'Expected yearly change in net sales, USD';
COMMENT ON COLUMN mart.price_actions.contribution_effect IS 'Expected yearly change in contribution, USD';
COMMENT ON COLUMN mart.price_actions.effect_low IS 'The same if customers react more strongly: low end of the elasticity range or 1.5 times the estimate';
COMMENT ON COLUMN mart.price_actions.effect_high IS 'The same if customers react less: high end of the elasticity range';
COMMENT ON COLUMN mart.price_actions.decision IS 'Raise, Catch up, Test first or Hold';
COMMENT ON COLUMN mart.price_actions.reason IS 'Reason in words';
COMMENT ON TABLE mart.campaign_results IS 'Return of each campaign, measured against regions without the campaign.';
COMMENT ON COLUMN mart.campaign_results.campaign_id IS 'Campaign';
COMMENT ON COLUMN mart.campaign_results.baseline_sales IS 'Net sales expected without the campaign, USD';
COMMENT ON COLUMN mart.campaign_results.actual_sales IS 'Net sales during the campaign, USD';
COMMENT ON COLUMN mart.campaign_results.uplift IS 'Extra orders as a fraction of the baseline';
COMMENT ON COLUMN mart.campaign_results.std_error IS 'Standard error of the uplift (log scale)';
COMMENT ON COLUMN mart.campaign_results.incremental_sales IS 'Extra net sales, USD';
COMMENT ON COLUMN mart.campaign_results.incremental_profit IS 'Extra contribution before the campaign cost, USD';
COMMENT ON COLUMN mart.campaign_results.profit_low IS 'Lower end of the 80% range, USD';
COMMENT ON COLUMN mart.campaign_results.profit_high IS 'Upper end of the 80% range, USD';
COMMENT ON COLUMN mart.campaign_results.spend IS 'Money spent, USD';
COMMENT ON COLUMN mart.campaign_results.roi IS 'Extra contribution less spend, divided by spend';
COMMENT ON COLUMN mart.campaign_results.verdict IS 'Repeat; Promising, test again; Unproven, test again; or Stop or redesign';
COMMENT ON TABLE mart.market_scores IS 'Opportunity score of each state: real construction activity (60%) and our synthetic position (40%).';
COMMENT ON COLUMN mart.market_scores.state IS 'Postal code of the state';
COMMENT ON COLUMN mart.market_scores.state_name IS 'Name of the state';
COMMENT ON COLUMN mart.market_scores.region IS 'Census region';
COMMENT ON COLUMN mart.market_scores.division IS 'Census division';
COMMENT ON COLUMN mart.market_scores.population IS 'Residents';
COMMENT ON COLUMN mart.market_scores.permits_12m IS 'Authorized homes, last 12 months';
COMMENT ON COLUMN mart.market_scores.permits_prior_12m IS 'Authorized homes, 12 months before';
COMMENT ON COLUMN mart.market_scores.permit_growth IS 'Change of the permits as a fraction';
COMMENT ON COLUMN mart.market_scores.permits_per_1000 IS 'Authorized homes per 1,000 residents';
COMMENT ON COLUMN mart.market_scores.value_12m_musd IS 'Construction value of the permits, million USD';
COMMENT ON COLUMN mart.market_scores.single_family_share IS 'Share of single-family homes';
COMMENT ON COLUMN mart.market_scores.precip_in IS 'Mean yearly precipitation, inches';
COMMENT ON COLUMN mart.market_scores.net_sales_12m IS 'Synthetic net sales, last 12 months, USD';
COMMENT ON COLUMN mart.market_scores.sales_growth IS 'Change of net sales as a fraction';
COMMENT ON COLUMN mart.market_scores.sales_per_permit IS 'Net sales per home in single-family equivalents, USD';
COMMENT ON COLUMN mart.market_scores.penetration_index IS 'Sales per home against the US average (1 = average)';
COMMENT ON COLUMN mart.market_scores.distributors IS 'Distributors in the state';
COMMENT ON COLUMN mart.market_scores.permits_per_distributor IS 'Authorized homes per distributor';
COMMENT ON COLUMN mart.market_scores.size_score IS 'Rank of the housing volume, 0 to 100';
COMMENT ON COLUMN mart.market_scores.growth_score IS 'Rank of the permit growth, 0 to 100';
COMMENT ON COLUMN mart.market_scores.intensity_score IS 'Rank of permits per resident, 0 to 100';
COMMENT ON COLUMN mart.market_scores.weather_score IS 'Rank of the precipitation, 0 to 100';
COMMENT ON COLUMN mart.market_scores.gap_score IS 'Rank of the gap to average sales per home, 0 to 100';
COMMENT ON COLUMN mart.market_scores.access_score IS 'Rank of permits per distributor, 0 to 100';
COMMENT ON COLUMN mart.market_scores.attractiveness IS 'Weighted size, growth, intensity and weather scores';
COMMENT ON COLUMN mart.market_scores.opportunity IS 'Weighted gap and access scores';
COMMENT ON COLUMN mart.market_scores.score IS '60% attractiveness and 40% opportunity';
COMMENT ON COLUMN mart.market_scores.rank IS 'Place among the 50 states';
COMMENT ON COLUMN mart.market_scores.headroom_usd IS 'Extra yearly net sales if the state reached the average sales per home, USD';
COMMENT ON COLUMN mart.market_scores.position IS 'Recommended role: Invest, Defend and grow, Selective or Maintain';
COMMENT ON TABLE mart.anomalies IS 'Unusual movements of the last six months.';
COMMENT ON COLUMN mart.anomalies.anomaly_id IS 'Number of the finding';
COMMENT ON COLUMN mart.anomalies.month IS 'Last month of the movement';
COMMENT ON COLUMN mart.anomalies.area IS 'Returns, Discounts, Material cost or Freight';
COMMENT ON COLUMN mart.anomalies.item IS 'Product, distributor or family';
COMMENT ON COLUMN mart.anomalies.measure IS 'Ratio that moved';
COMMENT ON COLUMN mart.anomalies.value IS 'Value in the unusual months';
COMMENT ON COLUMN mart.anomalies.usual IS 'Mean of the 18 months before';
COMMENT ON COLUMN mart.anomalies.z IS 'Distance from the usual value in spreads';
COMMENT ON COLUMN mart.anomalies.impact_usd IS 'Cost above the usual level, USD';
COMMENT ON COLUMN mart.anomalies.message IS 'Finding in words';
