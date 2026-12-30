-- WeatherIQ database. Money is numeric(12,2) in US dollars; months are stored as the first day of the month.
--   market : REAL public data (Census, FRED, BLS, NOAA, product pages, retailer pages)
--   core   : SYNTHETIC commercial data (orders, customers, costs, rebates, stock, budgets, campaigns)
--   mart   : views that define every metric once; the app, Excel, Power BI and the assistant read from here
--   app    : state that users change in the application
--   audit  : data sources and the results of the data checks

DROP SCHEMA IF EXISTS mart, app, core, market, audit CASCADE;
CREATE SCHEMA market;
CREATE SCHEMA core;
CREATE SCHEMA mart;
CREATE SCHEMA app;
CREATE SCHEMA audit;

-- ---------------------------------------------------------------- real public data
CREATE TABLE market.states (
    state char(2) PRIMARY KEY, state_name text NOT NULL, fips char(2) NOT NULL UNIQUE,
    region text NOT NULL, division text NOT NULL, population integer, precip_normal_in numeric(6,2)
);
CREATE TABLE market.permits (
    month date NOT NULL, state char(2) NOT NULL,
    units_1 integer NOT NULL, units_2to4 integer NOT NULL, units_5plus integer NOT NULL,
    value_1_kusd bigint NOT NULL, value_total_kusd bigint NOT NULL,
    PRIMARY KEY (month, state)
);
CREATE TABLE market.series (
    series_id text PRIMARY KEY, name text NOT NULL, source text NOT NULL, unit text NOT NULL,
    seasonally_adjusted boolean NOT NULL, release_lag_months smallint NOT NULL, url text NOT NULL,
    last_month date, retrieved date
);
CREATE TABLE market.macro (
    series_id text NOT NULL, month date NOT NULL, value double precision NOT NULL,
    PRIMARY KEY (series_id, month)
);
CREATE TABLE market.product_specs (
    product_line text PRIMARY KEY, perms_method_a numeric, perms_method_b numeric, water_resistance_cm numeric,
    water_note text, uv_days integer, basis_weight_oz_yd2 numeric, air_note text, warranty text, install_method text,
    spec_url text, retrieved date
);
CREATE TABLE market.competitor_specs (
    brand text, product text, category text, perms numeric, perms_note text, water_resistance_cm numeric,
    water_note text, uv_days integer, warranty text, warranty_years integer, install_method text, labor_note text,
    distribution_note text, spec_url text, retrieved date, PRIMARY KEY (brand, product)
);
CREATE TABLE market.retail_prices (
    brand text, product text, category text, size text, coverage_sqft numeric, retailer text, url text,
    price_usd numeric(10,2), usd_per_sqft numeric(10,4), retrieved date
);
CREATE TABLE market.page_findings (
    finding_id integer PRIMARY KEY, product text, page_url text, check_type text, quoted_text text,
    observation text, suggested_action text, retrieved date
);

-- ---------------------------------------------------------------- synthetic commercial data
CREATE TABLE core.channels (channel_id smallint, channel_name text NOT NULL, description text);
CREATE TABLE core.distribution_centers (dc char(3), location text NOT NULL);
CREATE TABLE core.products (
    sku_id smallint, sku_code text NOT NULL, product_name text NOT NULL, product_line text NOT NULL, family text NOT NULL,
    width_in numeric, length_ft numeric, unit text NOT NULL, coverage_sqft numeric, weight_lb numeric,
    retail_anchor_usd numeric(10,2), price_basis text, spec_url text
);
CREATE TABLE core.legacy_products (sku_code text, product_name text, replaced_by text, discontinued_on date);
CREATE TABLE core.distributors (
    distributor_id smallint, distributor_name text NOT NULL, state char(2) NOT NULL, dc char(3) NOT NULL,
    agreement_tier text NOT NULL
);
CREATE TABLE core.customers (
    customer_id smallint, customer_name text NOT NULL, customer_type text NOT NULL, channel_id smallint NOT NULL,
    state char(2) NOT NULL, trade_discount numeric(5,3), cash_discount numeric(5,3), distributor_id smallint,
    customer_since date, active boolean NOT NULL
);
CREATE TABLE core.campaigns (
    campaign_id smallint, campaign_name text NOT NULL, campaign_type text NOT NULL, family text NOT NULL,
    region text NOT NULL, start_month date NOT NULL, end_month date NOT NULL,
    budget_usd numeric(12,2), actual_spend_usd numeric(12,2), leads integer, promo_discount numeric(5,3)
);
CREATE TABLE core.discount_policy (channel_id smallint, special_limit numeric(5,3));
CREATE TABLE core.rebate_tiers (tier text, min_yearly_sales numeric(12,2), rebate_rate numeric(5,3));
CREATE TABLE core.price_list (
    month date, sku_id smallint, region text, list_price numeric(10,2) NOT NULL, unit_cost numeric(10,4) NOT NULL
);
CREATE TABLE core.order_lines (
    line_id integer, order_id integer NOT NULL, line_no smallint NOT NULL, order_date date NOT NULL,
    customer_id smallint NOT NULL, distributor_id smallint, sku_id smallint NOT NULL, channel_id smallint NOT NULL,
    dc char(3) NOT NULL, quantity integer NOT NULL, list_price numeric(10,2) NOT NULL, gross_sales numeric(12,2) NOT NULL,
    trade_discount numeric(12,2) NOT NULL, volume_discount numeric(12,2) NOT NULL, promo_discount numeric(12,2) NOT NULL,
    special_discount numeric(12,2) NOT NULL, special_discount_pct numeric(6,4) NOT NULL, approval_code text,
    invoiced_sales numeric(12,2) NOT NULL, rebate numeric(12,2) NOT NULL, cash_discount numeric(12,2) NOT NULL,
    material_cost numeric(12,2) NOT NULL, conversion_cost numeric(12,2) NOT NULL, overhead_cost numeric(12,2) NOT NULL,
    freight_cost numeric(12,2) NOT NULL, commission numeric(12,2) NOT NULL, rush_order boolean NOT NULL
);
CREATE TABLE core.returns (
    return_id integer, line_id integer NOT NULL, return_date date NOT NULL, quantity integer NOT NULL,
    reason text NOT NULL, credit numeric(12,2) NOT NULL
);
CREATE TABLE core.rebates (
    rebate_id integer, partner_type char(1) NOT NULL, partner_id smallint NOT NULL, eligible_sales numeric(14,2) NOT NULL,
    accrued numeric(12,2) NOT NULL, agreement_tier text NOT NULL, earned_tier text NOT NULL,
    earned numeric(12,2) NOT NULL, paid numeric(12,2) NOT NULL, status text NOT NULL, quarter_start date NOT NULL
);
CREATE TABLE core.inventory (
    month date, dc char(3), sku_id smallint, opening_units integer, received_units integer, expedited_units integer,
    shipped_units integer, closing_units integer, lead_time_days smallint
);
CREATE TABLE core.budget (
    month date, family text, region text, net_sales numeric(14,2), gross_profit numeric(14,2), units integer
);
CREATE TABLE core.listings (
    listing_id integer, system text NOT NULL, sku_code text, product_name text, status text, width_value numeric,
    width_unit text, length_value numeric, length_unit text, perm_rating numeric, weight_lb numeric, uv_days numeric,
    warranty text, price_usd numeric(10,2), distributor text, image_url text, updated_on date
);

-- ---------------------------------------------------------------- application state
CREATE TABLE app.listing_issues (
    issue_id integer PRIMARY KEY, listing_id integer NOT NULL, system text NOT NULL, sku_code text NOT NULL,
    issue text NOT NULL, field text NOT NULL, severity text NOT NULL, found text, expected text, action text NOT NULL,
    owner text NOT NULL, status text NOT NULL DEFAULT 'Open' CHECK (status IN ('Open', 'In review', 'Corrected', 'Dismissed')),
    note text, updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE app.launch_tasks (
    task_id smallint PRIMARY KEY, phase text NOT NULL, task text NOT NULL, department text NOT NULL,
    start_date date NOT NULL, due_date date NOT NULL, depends_on smallint[] NOT NULL DEFAULT '{}',
    is_gate boolean NOT NULL DEFAULT false, progress smallint NOT NULL DEFAULT 0 CHECK (progress BETWEEN 0 AND 100),
    note text NOT NULL DEFAULT '', updated_at timestamptz NOT NULL DEFAULT now(), CHECK (due_date >= start_date)
);

-- ---------------------------------------------------------------- audit
CREATE TABLE audit.sources (
    dataset text PRIMARY KEY, provider text NOT NULL, kind text NOT NULL CHECK (kind IN ('Real', 'Estimated', 'Synthetic')),
    url text NOT NULL, rows_loaded integer, last_period text, retrieved date, used_for text
);
CREATE TABLE audit.checks (
    check_id smallint PRIMARY KEY, area text NOT NULL, check_name text NOT NULL, passed boolean NOT NULL,
    detail text NOT NULL, checked_at timestamptz NOT NULL DEFAULT now()
);
