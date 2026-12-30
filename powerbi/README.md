# Power BI project

`WeatherIQ.pbip` is a Power BI project in Microsoft's text format: a semantic model with 17 tables, 16 relationships and 79 DAX measures, and a report with six pages. All sales, prices, costs and rebates are synthetic. They are not DuPont results.

| Page | Question it answers |
|---|---|
| Executive overview | Are sales, profit and margin on plan? |
| Price and profit | What changed profit, and how much of the list price is left at the end? |
| Products and prices | Which products earn money, and what does a price change do? |
| Discounts and rebates | Where do discounts leak, and what do we owe our partners? |
| Markets | Which states offer room to grow? |
| Demand forecast | What demand should we plan for? |

## Open the report

You need Power BI Desktop (Windows, free).

1. Download this repository and open `powerbi/WeatherIQ.pbip`.
2. The report opens without data. Choose **Transform data > Edit parameters** and set **DataFolder** to the full path of `powerbi\data\` on your computer. Keep the backslash at the end.
3. Choose **Refresh**. Loading takes about a minute.

## No Power BI? Open the Excel version

`weatheriq_data_model.xlsx` holds the same tables, relationships and measures in an Excel data model, with PivotTables, slicers and a chart. It needs Excel for Windows and nothing else. Power BI Desktop can also import it: **File > Import > Power Query, Power Pivot, Power View**.

## What is in this folder

| File | Content | Written by |
|---|---|---|
| `queries/*.pq` | 19 Power Query scripts that load and shape the data | hand |
| `measures.dax` | All measures with a description, a folder and a number format | hand |
| `theme.json` | Colors and fonts, the same as in the web application | hand |
| `data/*.csv` | Star schema extracts from PostgreSQL | `python -m weatheriq powerbi` |
| `WeatherIQ.SemanticModel/` | The model in TMDL, put together from the scripts and measures above | `python -m weatheriq powerbi` |
| `WeatherIQ.Report/` | The report pages in PBIR | `python -m weatheriq powerbi` |
| `weatheriq_data_model.xlsx` | The Excel version | `python tools/excel_data_model.py build` |

## What was tested, and what was not

- **Queries, relationships and measures:** Excel's Power Query and DAX engine ran all of them. 2,047 values were compared with the Python and SQL results of the platform, with no difference (`python tools/excel_data_model.py check`). They cover 30 combinations of period and filter, the profit bridge, the price waterfall, the what-if price, rebates, markets and the forecast.
- **Project files:** every JSON file is valid under Microsoft's published schemas. A test in `tests/` repeats this check.
- **Not tested:** the report pages have not been opened in Power BI Desktop, because it was not available on the computer used for this project. A visual may need a small correction after the first opening.

## Notes on the DAX

- Growth against last year is shown only when both periods are complete. Otherwise the measure returns blank instead of a misleading number.
- The profit bridge is calculated per product, channel and region, then added up. The steps therefore always add up to the change in gross profit.
- Amounts are stored as decimal numbers. The currency type of DAX rounds prices per unit to four digits, which is too coarse for a price per square foot.
- Excel's engine has no `SELECTEDVALUE`. The measures use `HASONEVALUE` instead, so one file works in both programs.

The base theme `CY24SU10.json` belongs to Microsoft and is used under the MIT license.
