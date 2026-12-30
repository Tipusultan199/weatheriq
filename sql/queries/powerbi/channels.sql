-- Sales channels with the limit for special discounts
SELECT channel_id, c.channel_name, c.description, d.special_limit FROM core.channels c JOIN core.discount_policy d USING (channel_id) ORDER BY channel_id;
