-- Added after the bulk load, so loading stays fast and any bad row still stops the pipeline.
ALTER TABLE market.permits ADD FOREIGN KEY (state) REFERENCES market.states;
ALTER TABLE market.macro ADD FOREIGN KEY (series_id) REFERENCES market.series;
ALTER TABLE core.channels ADD PRIMARY KEY (channel_id);
ALTER TABLE core.distribution_centers ADD PRIMARY KEY (dc);
ALTER TABLE core.products ADD PRIMARY KEY (sku_id), ADD UNIQUE (sku_code);
ALTER TABLE core.legacy_products ADD PRIMARY KEY (sku_code);
ALTER TABLE core.distributors ADD PRIMARY KEY (distributor_id), ADD FOREIGN KEY (state) REFERENCES market.states;
ALTER TABLE core.customers ADD PRIMARY KEY (customer_id), ADD FOREIGN KEY (state) REFERENCES market.states,
    ADD FOREIGN KEY (channel_id) REFERENCES core.channels, ADD FOREIGN KEY (distributor_id) REFERENCES core.distributors;
ALTER TABLE core.campaigns ADD PRIMARY KEY (campaign_id);
ALTER TABLE core.discount_policy ADD PRIMARY KEY (channel_id);
ALTER TABLE core.rebate_tiers ADD PRIMARY KEY (tier);
ALTER TABLE core.price_list ADD PRIMARY KEY (sku_id, region, month), ADD FOREIGN KEY (sku_id) REFERENCES core.products;
ALTER TABLE core.order_lines ADD PRIMARY KEY (line_id), ADD UNIQUE (order_id, line_no), ADD UNIQUE (order_id, sku_id),
    ADD FOREIGN KEY (customer_id) REFERENCES core.customers, ADD FOREIGN KEY (distributor_id) REFERENCES core.distributors,
    ADD FOREIGN KEY (sku_id) REFERENCES core.products, ADD FOREIGN KEY (channel_id) REFERENCES core.channels,
    ADD FOREIGN KEY (dc) REFERENCES core.distribution_centers,
    ADD CHECK (quantity > 0), ADD CHECK (invoiced_sales > 0 AND gross_sales >= invoiced_sales);
ALTER TABLE core.returns ADD PRIMARY KEY (return_id), ADD UNIQUE (line_id), ADD FOREIGN KEY (line_id) REFERENCES core.order_lines;
ALTER TABLE core.rebates ADD PRIMARY KEY (rebate_id), ADD UNIQUE (partner_type, partner_id, quarter_start);
ALTER TABLE core.inventory ADD PRIMARY KEY (month, dc, sku_id), ADD FOREIGN KEY (sku_id) REFERENCES core.products,
    ADD CHECK (closing_units >= 0);
ALTER TABLE core.budget ADD PRIMARY KEY (month, family, region);
ALTER TABLE core.listings ADD PRIMARY KEY (listing_id);
ALTER TABLE app.listing_issues ADD FOREIGN KEY (listing_id) REFERENCES core.listings;
