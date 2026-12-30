# Project status

Last update: December 30, 2026. Data up to November 2026.

## Done

| Requirement | Result | Where |
| --- | --- | --- |
| 1. Data | Public data from Census, FRED, BLS and NOAA, product and competitor pages; synthetic business with 500,000 order lines; 19 checks on every build | `backend/weatheriq/ingest`, `synth`, `sql/`, [data dictionary](docs/data_dictionary.md) |
| 2. Dashboard | 13 pages with filters, maps, drill-down and downloads | `frontend/src`, [screenshots](docs/screenshots.md) |
| 3. Pricing | Simulator, bridge, waterfall, elasticity, rebates, leakage, price proposals, three scenarios | Page Pricing Simulator, `deliverables/pricing_and_rebate_simulator.xlsx` |
| 4. Market | State scores, specifications, shelf prices, competitor answers | Page Market Intelligence, `deliverables/market_research_report.pdf` |
| 5. Forecast | Seasonal naive, SARIMA, Prophet, XGBoost and their average; stock plan | `backend/weatheriq/forecast`, `notebooks/01_demand_forecast.ipynb` |
| 6. EcoShield | Business case, workbook, launch tracker | Page Product Commercialization, `deliverables/` |
| 7. Assistant | Checked analyses, SQL console, optional Claude | `backend/weatheriq/assistant` |
| 8. Product data | Seven kinds of listing errors, score, correction workflow | Page Product Data Quality |
| 9. Technology | Python, PostgreSQL, FastAPI, React, TypeScript, Tailwind CSS, ECharts, Excel, Power BI, Docker, GitHub Actions | [README](README.md#how-it-is-built) |
| 10. Design | Navy and teal, light and dark, desktop and phone | `frontend/src/components` |
| 11. Deliverables | Four workbooks, two presentations, three PDFs, Power BI project, three notebooks | [README](README.md#documents-to-open-first) |
| 12. Quality | Automated tests and manual checks | [Quality assurance](docs/quality_assurance.md) |

## Open

| Task | Needs |
| --- | --- |
| First run of GitHub Actions and Docker | Repository on GitHub |
| Open `powerbi/WeatherIQ.pbip` once and correct visuals if needed | Power BI Desktop |
| Try the assistant with Claude | API access |

## Continue the work

- Commands: [README](README.md#start-it). Settings: `.env.example`.
- New public data each month: `python -m weatheriq ingest build forecast publish exports powerbi`, then
  `python tools/data_dictionary.py`, `python tools/screenshots.py`, and the numbers in the README (a test names the ones
  that changed).
- After a change in the web application: `npm --prefix frontend run format`, `npm --prefix frontend test`, then the
  browser tests.
