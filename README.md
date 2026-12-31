# WeatherIQ

**One platform for the product marketing of a building-wrap line: what changed profit, which prices to move, where to grow, what to order, and whether to launch a new product.**

[![tests](https://github.com/Tipusultan199/weatheriq/actions/workflows/ci.yml/badge.svg)](https://github.com/Tipusultan199/weatheriq/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-00726d)](LICENSE)

**[Open the live demo](https://tipusultan199.github.io/weatheriq/)** (all 13 pages, nothing to install) · [Slides](deliverables/weatheriq_executive_presentation.pptx) · [Pictures](docs/screenshots.md)

[![Executive overview with key figures, monthly sales against budget, and what changed](docs/screenshots/01-executive-overview.png)](https://tipusultan199.github.io/weatheriq/)

> **What is real here.** Building permits, housing starts, producer prices, product specifications and shelf prices are public data. Sales, costs, customers and rebates are **synthetic**, because companies do not publish them. Nothing in this project shows DuPont's results, and DuPont is not connected with it. [Disclaimer](DISCLAIMER.md)

## Questions a product manager asks

The answers come from the built-in assistant and use the synthetic business. A test compares every number in this table with the database.

| Question | Answer | Page |
| --- | --- | --- |
| Why did profitability decline last quarter? | Gross profit fell 7.6% to $21.2M. Material took $1.64M; higher list prices gave back $770K. | [Profitability](docs/screenshots/05-profitability-analysis.png) |
| Which distributors receive excessive discounts? | 12 of 150. They cause 96% of all discount outside the policy, $558K a year. | [Customers](docs/screenshots/06-customers.png) |
| Which products should receive a price increase? | 26 products, by 2% to 5%. Worth $1.57M of contribution a year. 4 more need a regional test first. | [Pricing](docs/screenshots/04-pricing-simulator.png) |
| What happens if manufacturing costs increase by 8%? | Contribution falls from $66.4M to $56.8M. A net price increase of 4.8% would cover it. | [Pricing](docs/screenshots/04-pricing-simulator.png) |
| Which states offer the greatest market opportunities? | South Carolina, Tennessee and Idaho. Six under-served states are worth $11.3M of net sales. | [Market](docs/screenshots/07-market-intelligence.png) |
| What is our expected demand for the next 12 months? | 3,419,129 units, +0.6%, with the peak in July. Error in a test year the model had never seen: 6.6%. | [Forecast](docs/screenshots/08-demand-forecasting.png) |
| Which customers generate high revenue but low profitability? | 107 large accounts buy $45.8M at a margin of 24.2%; the average is 33.4%. The main reason is rush orders. | [Customers](docs/screenshots/06-customers.png) |
| How does our price compare with competitors? | On public shelves, HomeWrap costs $0.224 per square foot, comparable wraps $0.089 to $0.229. | [Market](docs/screenshots/07-market-intelligence.png) |
| Is the EcoShield investment worth it? | Yes, but in steps: net present value $1.28M, internal return 16.8%. It needs 83% of the planned volume. | [Launch](docs/screenshots/10-business-case.png) |

## What it does

| Task | In WeatherIQ |
| --- | --- |
| **Pricing and margin** | Simulator for prices, discounts, rebates, costs and volume; profit bridge; price waterfall; elasticity for each product family; price proposals for products and customers |
| **Rebates and discounts** | Rebates earned, booked and paid for each partner; discounts without approval or above the limit |
| **Market and competitors** | Real permits, starts and producer prices; score for all 50 states; specifications of 15 wraps from six brands; price per square foot from 66 public listings |
| **Demand and stock** | Four forecasting methods and their average, compared without looking ahead; order proposals for 250 stock positions |
| **New products** | Business case of a hypothetical recycled-content wrap; positioning, go-to-market plan, risks, and a launch tracker with 28 tasks |
| **Campaigns** | Return of 40 campaigns, measured against regions without the campaign |
| **Product information** | 254 listings in five systems checked for wrong specifications, missing fields, duplicates, mixed units and old products, with a correction workflow |
| **Reporting** | Excel, PowerPoint and PDF for any filter; a monthly run that renews data, forecast and documents |
| **Assistant** | Questions in plain English, with numbers, chart, reasons and next steps |

[All 13 pages in pictures](docs/screenshots.md)

## Documents to open first

| File | Content |
| --- | --- |
| [Executive presentation](deliverables/weatheriq_executive_presentation.pptx) | 15 slides for leadership, with editable charts and speaker notes |
| [Pricing and rebate simulator](deliverables/pricing_and_rebate_simulator.xlsx) | Excel: change prices, costs, discounts and rebates and see the result; PivotTables |
| [Financial model](deliverables/weatheriq_financial_model.xlsx) | Excel: five years of EcoShield with scenarios, sensitivity and break-even |
| [Launch tracker](deliverables/launch_tracker.xlsx) | Excel: roadmap, gates, responsibilities, risks, budget; a delay moves every task that depends on it |
| [EcoShield business case](deliverables/ecoshield_business_case.pdf) | 12 pages from the market to the investment decision |
| [Market research report](deliverables/market_research_report.pdf) | 9 pages from public data only |
| [Executive report](deliverables/weatheriq_executive_report.pdf) | The monthly report, also as [Excel](deliverables/weatheriq_executive_report.xlsx) and [PowerPoint](deliverables/weatheriq_executive_report.pptx) |
| [Power BI project](powerbi/README.md) | Six report pages, 79 DAX measures, 19 Power Query scripts; the same model as an [Excel workbook](powerbi/weatheriq_data_model.xlsx) |
| Notebooks | [Forecast](notebooks/01_demand_forecast.ipynb), [price elasticity](notebooks/02_price_elasticity.ipynb), [customer groups](notebooks/03_customer_groups.ipynb) |

## Can the numbers be trusted?

- **Every key figure is calculated twice**, in SQL and in pandas. The web pages, Excel, PowerPoint, PDF and Power BI data are compared with the same database.
- **The analysis must find what the generator hid.** It found all 12 distributors with excessive discounts and all 70 errors in product listings, without a false alarm. The true price elasticity lies inside the 95% range for 6 of 7 product families.
- **The assistant cannot invent a number.** It uses tested calculations. If a language model writes the text, every number in it is compared with the results, and a text with an unknown number is thrown away.
- **The forecast never sees the future.** Public data counts only after its publication date, and the last 12 months were not used to choose the model.

[Quality assurance](docs/quality_assurance.md) lists all checks, their results, and what was not tested. [Methodology](docs/methodology.md) explains each calculation, and the [data dictionary](docs/data_dictionary.md) every column.

## Start it

The [live demo](https://tipusultan199.github.io/weatheriq/) shows recorded answers. The full version calculates every filter, scenario and question from its database.

**With Docker.** The first start creates the data and takes a few minutes.

```bash
git clone https://github.com/Tipusultan199/weatheriq.git
cd weatheriq
docker compose up --build
```

Then open http://localhost:8000.

<details>
<summary><b>Without Docker</b> (Python 3.12 or 3.13, Node.js 24, PostgreSQL 19)</summary>

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]" -c constraints.txt
npm --prefix frontend ci
npm --prefix frontend run build

# An empty database. Windows PowerShell: $env:DATABASE_URL = "..."
export DATABASE_URL=postgresql://user:password@localhost:5432/weatheriq
python -m weatheriq build serve
```

| Command | Effect |
| --- | --- |
| `python -m weatheriq ingest` | Download new public data |
| `python -m weatheriq build` | Create the synthetic business, fill the database, run all analyses and the 19 data checks |
| `python -m weatheriq forecast publish` | Train and compare the models again (needs `pip install -e ".[forecast]"`) |
| `python -m weatheriq exports powerbi` | Write all documents and the Power BI project |
| `python -m weatheriq serve` | Start the web application |
| `python -m pytest` | Run the tests; the browser tests need `python -m playwright install chromium` |

</details>

<details>
<summary><b>Optional: Claude for the assistant</b></summary>

The assistant works without a language model. With one, it also understands free questions. The model chooses among the tested calculations and writes the explanation; it cannot change data.

```bash
pip install -e ".[assistant]"
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
export WEATHERIQ_LLM=1
python -m weatheriq serve
```

The default model is Claude Opus 5.6, which needs an account with 30-day data retention. If it declines a request, the API passes the request to another Claude model.

</details>

## How it is built

![Public and synthetic data go through a Python pipeline into PostgreSQL, and from there to the web application, the assistant and the files](docs/architecture.svg)

| Folder | Content |
| --- | --- |
| [`sql/`](sql) | Tables, metrics, security, and every query of the application |
| [`backend/weatheriq/`](backend/weatheriq) | Pipeline, analyses, forecast, assistant, API, exports |
| [`frontend/src/`](frontend/src) | Web application (React, TypeScript, Tailwind CSS, ECharts) |
| [`data/`](data) | Public data with sources, product facts, saved forecasts |
| [`powerbi/`](powerbi) | Power BI project |
| [`tests/`](tests) | Formulas, database, API, assistant, documents, and every page in a browser |
| [`tools/`](tools) | Checks with Excel, screenshots, data dictionary, static demo |

## Limits

- The business is synthetic. Its margins, savings and returns show what the methods calculate, not what anyone achieved.
- Its demand was built from the same building permits that the forecast uses, so forecasts with real sales will be less accurate.
- Shelf prices are single listings from one day. The project makes no claim about market shares.
- The Power BI report pages were checked against Microsoft's schemas, but not yet opened in Power BI Desktop.

[More about the limits](docs/methodology.md#13-limits)

---

Portfolio project by Tipu Sultan.

Tyvek®, FlexWrap™ and StraightFlash™ are trademarks of affiliates of DuPont de Nemours, Inc. [Disclaimer](DISCLAIMER.md) · [MIT license](LICENSE)
