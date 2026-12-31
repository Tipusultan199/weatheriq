# Methodology

How the numbers in WeatherIQ are made, how far they can be trusted, and where they stop. The tables and columns are
described in the [data dictionary](data_dictionary.md), the results of the tests in [quality assurance](quality_assurance.md).

1. [Real, estimated and synthetic](#1-real-estimated-and-synthetic)
2. [Public data](#2-public-data)
3. [The synthetic business](#3-the-synthetic-business)
4. [Sales and profit](#4-sales-and-profit)
5. [Prices](#5-prices)
6. [Discounts, rebates and customers](#6-discounts-rebates-and-customers)
7. [Campaigns](#7-campaigns)
8. [State scores](#8-state-scores)
9. [Demand forecast and stock](#9-demand-forecast-and-stock)
10. [EcoShield business case](#10-ecoshield-business-case)
11. [Assistant](#11-assistant)
12. [Product data checks](#12-product-data-checks)
13. [Limits](#13-limits)

## 1. Real, estimated and synthetic

| Kind | What | Where it is used |
| --- | --- | --- |
| **Real** | Building permits, housing starts, mortgage rates, construction spending, producer prices, population, rainfall, published product specifications, public shelf prices | Market pages, state scores, forecast inputs, competitive comparison |
| **Estimated** | List prices and unit costs: derived from public shelf prices and real price indices | Price list of the synthetic business |
| **Synthetic** | Orders, customers, distributors, discounts, rebates, returns, freight, stock, budget, campaigns, listing errors | All sales, profit, price and customer figures |

DuPont does not publish sales, costs or prices to distributors for these products, so the commercial side is generated.
Nothing in it says how the real business performs. Every page, slide, workbook and PDF repeats this.

## 2. Public data

`python -m weatheriq ingest` downloads four groups of files and stores them in `data/real`:

- **Census Bureau, Building Permits Survey:** authorized homes by state, month and building size since 2019.
- **FRED:** housing starts, permits and completions for the US and its regions, and the 30-year mortgage rate.
- **Bureau of Labor Statistics:** producer prices of resins, plastic film, plastic construction products, roofing,
  construction materials and trucking.
- **Census Bureau, Construction Spending:** private residential and nonresidential construction.

Population comes from the Census estimates, rainfall from NOAA. If a source does not answer, the pipeline keeps the last
good copy and says so.

**Specifications and shelf prices** were read once from public product pages and stored with the address and the date.
Pages that do not allow automated reading were left out, among them Home Depot and Lowe's. If a page gives no clear
warranty term, the table says where to find it instead of guessing.

**Shelf prices are compared per square foot**, because roll sizes differ. They are single listings of one day. They are
not a price history, not a market average and not a price to distributors. The project makes no market share claims,
because no public source supports them.

## 3. The synthetic business

The generator (`backend/weatheriq/synth`) draws exactly 500,000 order lines from January 2021 to the last month with
public permits, for 50 real product sizes, 2,000 invented customers and 150 invented distributors. The random numbers
start from a fixed seed, so the same public data always gives the same business.

**Demand** follows the real market. Residential products follow the permits of the customer's own state with a delay of
one to three months; commercial products follow private nonresidential construction. Season depends on the climate of
the region, and each product family has its own trend.

**List prices** start at the public shelf price less an assumed reseller margin of 28%. They then follow a history of
price rounds, with small differences between products and regions. **Material cost** follows the real producer prices of
resin and film, **freight** the real price index of trucking.

**Planted effects.** The generator hides known effects in the data and writes them to a separate file that the analysis
never reads. The tests then check whether the platform finds them:

| Planted effect | Found by | Result |
| --- | --- | --- |
| Price elasticity of each product family | Panel regression | 6 of 7 true values inside the 95% range; mean error 0.09, against 0.75 for a simple line |
| 12 distributors with large, mostly unapproved discounts | Discount rules | 12 of 12 found, none wrongly |
| 70 errors in product listings | Product data checks | 70 of 70 found, none wrongly |
| Large customers who cost too much to serve | Customer groups | 97% found; 64% of the group are planted cases |
| 6 states with too few distributors | State scores | All 6 marked as underserved. 8 more states are marked, because sales also vary by chance |
| True effect of 40 campaigns | Campaign returns | 34 true values inside the 80% range (32 expected). All 15 with the advice "Repeat" and all 19 with "Stop or redesign" are judged correctly |
| Quality problem of FlexWrap 9 in from Dallas in July and August 2026 | Unusual movements | Found |
| 6 products with too much stock | Stock plan | 24 of 30 positions flagged |
| 7 products with a thin stock plan | Stock plan | 17 of 35 positions flagged; at the others the stock of the last month was sufficient |
| Overpaid rebates | Comparison of paid and earned amounts | All found |

This is the main advantage of synthetic data: with real data nobody knows the true answer.

## 4. Sales and profit

Each step from list price to profit is defined once, in [`sql/03_marts.sql`](../sql/03_marts.sql):

```
  list sales                         units x list price
- trade, volume, campaign and special discounts
= invoiced sales
- rebates, cash discounts, returns
= net sales
- material, conversion, plant overhead
= gross profit
- freight, commission
= contribution
```

Returns are booked on the original order line, so a month can still change a little when goods come back.

**Why did profit change?** The bridge compares a period with the same period of the year before, for each combination of
product, channel and region:

- **Volume:** change in units times last year's average profit per unit.
- **Mix:** the rest of the unit effect, because some combinations earn more per unit than others.
- **Price, discounts, costs:** the change of each item per unit times this year's units.

The parts add up to the whole change. A test checks that nothing stays unexplained.

## 5. Prices

**Elasticity** is the percent change in units for one percent change in price. A simple line through price and units is
misleading, because season, construction and inflation move both. The model therefore compares each product with other
products of its family in the same region and month. It is a weighted regression with fixed effects for product and
region and for region and month, with robust standard errors.

**Recommendations** follow rules a price manager can check (`analytics/pricing.py`):

1. Raise the price by the full step only if the elasticity is clearly above −1, so that sales do not fall either.
2. If the estimate leaves this open, test in one region first.
3. In price-sensitive families, only products that lag behind their family catch up.
4. No rise if the public shelf price is already far above other brands.
5. The gain must survive a stress test: the low end of the range or 1.5 times the estimate.

**The simulator** applies price, discount, rebate, cost and volume changes to the last 12 months. It assumes a constant
elasticity and leaves out two things that matter in practice: how competitors answer, and how long customers take to react.
The workbook repeats the same calculation with Excel formulas; a test compares both.

## 6. Discounts, rebates and customers

**Discount leakage** is a special discount without an approval code, or the part above the limit of the channel.

**Rebates** compare what was booked with the orders, what the partner earned at the reached tier, and what was paid.

**Customer groups** use two questions: does the customer belong to the largest 20% by net sales, and is the contribution
margin at most three points below the average? Smaller customers are grouped by size and growth. Rules were chosen over a
clustering method because a sales manager can repeat them; [notebook 3](../notebooks/03_customer_groups.ipynb) compares
both.

**Suggested price corrections** compare each customer with customers of the same channel and similar size. The proposal
closes half of the gap in discounts, within a limit, and suggests a charge where rush orders cause unusual freight cost.

## 7. Campaigns

The return of a campaign is measured against regions without the campaign (difference in differences), after removing
season and yearly level. Orders are used instead of dollars, because a few very large orders make dollars noisy. A single
campaign is still a noisy measurement, so each estimate is pulled towards the average of its type. Effects after the end
of a campaign are not counted, so the result is on the careful side. The page shows the 80% range next to each result.

## 8. State scores

| Part | Weight | Contents |
| --- | --- | --- |
| Attractiveness (real data) | 60% | Housing volume 45%, permit growth 25%, permits per resident 15%, rainfall 15% |
| Opportunity (synthetic position) | 40% | Gap to the average sales per home 65%, permits per distributor 35% |

Each part is the rank of the state from 0 to 100, so one extreme state cannot dominate the scale. The weights are
judgment, not an estimate. Homes in larger buildings count less, because they need less wall area per home. The dollar
potential of a state is the extra net sales it would bring at the average sales per home; it is a direction, not a plan.

## 9. Demand forecast and stock

**Models.** Seasonal naive (the same month of last year), SARIMA, Prophet, XGBoost and the average of the last three.
XGBoost also reads housing starts, permits, nonresidential spending, resin prices and mortgage rates.

**Validation without looking ahead.**

- The models are compared on 12-month forecasts from several earlier months, each trained only on data up to that month.
- The best model by WAPE on these forecasts is chosen. Only then is it measured on the last 12 months, which played no
  part in the choice.
- A public number counts as known only after its publication delay, for example two months for construction spending.
- All preparation, such as averages and logarithms, uses the training window only.

**Ranges** come from the errors of the earlier forecasts, separately for short, middle and long horizons, not from the
formula of a model.

| | Seasonal naive | SARIMA | Prophet | XGBoost | Average | XGBoost without indicators |
| --- | --- | --- | --- | --- | --- | --- |
| WAPE, validation | 8.2% | 8.2% | 9.6% | 8.0% | **6.7%** | 9.6% |
| WAPE, untouched last 12 months | 7.1% | 6.7% | 7.5% | 6.8% | **6.6%** | 7.2% |

WAPE is the sum of all absolute errors divided by the sum of actual units.

**How stable is the choice?** Not very. With one month less data SARIMA wins (7.2% against 7.9% for the average). The
models are close to each other, and all of them are only a little better than last year's numbers. The indicators help
XGBoost in validation and hardly in the test year.

**Stock.** The family forecast is split by each product's share at each distribution center. An order is due when stock
covers less than the lead time plus a safety stock of 1.65 standard deviations (95% service level). Stock for more than
three and a half months counts as too much.

## 10. EcoShield business case

EcoShield is a hypothetical wrap with recycled content. Only the permits and the comparison prices are real. Volume,
price premium, cost, investment and cannibalization are planning assumptions; each one is listed with its reason in
`data/reference/ecoshield.json`, on the page and in the workbook.

- Market: permitted homes times wall area per home, times the share that asks for sustainable products, times the share
  EcoShield wins.
- Sales taken from the own HomeWrap are subtracted.
- Cash flows after tax, with working capital, over five sales years and without a terminal value.
- Three scenarios and a sensitivity analysis for each assumption, with the points where the net present value is zero.

Python, the web page and the Excel workbook calculate the case independently; tests compare all three.

## 11. Assistant

The assistant answers with checked analyses, not with free text.

1. A question is matched to one of the analyses. Each runs fixed SQL or a tested function and returns numbers, a chart
   or a table, reasons and next steps. "How this was calculated" shows the SQL.
2. If no analysis fits, the assistant says so and names what it can answer.
3. With an API key, Claude can choose the analyses and write the explanation. It gets no write access and does not
   calculate. **Every number in its text is compared with the results; if one is missing there, the text is rejected** and
   the built-in answer is shown.

The SQL console has four safety layers: a parser that allows one SELECT on known tables, a read-only transaction, a
database role without write rights, and a time limit of five seconds.

## 12. Product data checks

The product master and the published specifications are compared with five invented systems: ERP, website, distributor
portal, retailer feed and catalog. The checks look for wrong specifications, missing fields, duplicate item codes, mixed
units, wrong distributors, discontinued products and unusual prices. The score is the share of checked fields without an
error. Corrections go through a small workflow with an owner, a status and a note.

Reading the public pages also turned up a few differences between them. They are listed with the quoted text and a
suggested action, as questions for the owner of the page, not as errors.

## 13. Limits

- **The business is invented.** Sales, margins, savings and returns show what the platform can calculate. They are not
  results that anyone achieved.
- **Demand is built from the same permits that feed the state scores and the forecast.** Real demand follows construction
  less closely, so real forecasts will be less accurate.
- **Public series are revised.** The forecast respects publication delays, but uses today's revised values for past
  months instead of the first published ones.
- **One date of shelf prices** shows a position, not a trend, and the sellers are not a random sample.
- **Specifications are compared as published.** Test methods differ between brands; the tables name the method.
- **Elasticity comes from normal price rounds.** It says little about large jumps, and nothing about the answer of
  competitors.
- **Prophet and XGBoost** ran from WebAssembly builds. With the native packages the forecast differs by 0.2%
  ([comparison](quality_assurance.md#8-fresh-installation)).
- **State weights and price limits are judgment** and should be set with the people who know the market.

With real data, the first steps would be: load orders and price agreements in the same structure, repeat the 19 data
checks, let sales confirm the 12-month results, and only then use the recommendations.
