# Quality assurance

What was checked, what came out, and how to repeat it. Results are from December 30 and 31, 2026, with public data up to
November 2026.

1. [Summary](#1-summary)
2. [One number everywhere](#2-one-number-everywhere)
3. [Data](#3-data)
4. [Formulas and models](#4-formulas-and-models)
5. [Assistant](#5-assistant)
6. [Web application](#6-web-application)
7. [Documents and Power BI](#7-documents-and-power-bi)
8. [Fresh installation](#8-fresh-installation)
9. [Mistakes these checks found](#9-mistakes-these-checks-found)
10. [Not tested](#10-not-tested)

## 1. Summary

| Question | Check | Result |
| --- | --- | --- |
| Are the financial formulas right? | Hand-calculated examples; every key figure calculated a second time in pandas | No difference |
| Do screens match the database? | API answers, page texts, exports and Power BI data compared with SQL | No difference |
| Do steps add up? | Price waterfall, profit bridge, rebates, stock movements | Nothing unexplained, 0 differences |
| Duplicates or wrong joins? | One mart row for each order line; totals before and after joins | 500,000 = 500,000 |
| Does a model look into the future? | Later data is changed, and the inputs must not change | Passed |
| Are the models compared fairly? | Same months, same data, choice before the test year | Passed |
| Do filters, buttons, navigation and exports work? | Browser tests on every page | 122 passed |
| Broken layouts or console errors? | Every page on a desktop, light and dark, and on a phone | None |
| Can the assistant invent numbers? | Every number in an answer compared with the query results | None found |
| Does it start from nothing? | Copy without generated files, new database; Docker on a new machine | Passed |

```bash
python -m pytest --ignore=tests/e2e      # formulas, data, database, API, assistant, documents, Power BI
python -m pytest tests/e2e               # every page in a browser
npm --prefix frontend test               # calculations in the browser
```

| Test group | Tests | Contents |
| --- | --- | --- |
| Formulas | 37 | Simulator, break-even, elasticity, rebates, net present value, launch schedule |
| Data | 11 | Public files, product list, generated orders, same seed gives same data |
| Forecast | 10 | No future data, same months for each model, choice and scores calculated again |
| Database | 26 | Key figures against pandas, bridge, budgets, planted effects |
| API | 51 | Every page, filters, wrong requests, workflows, downloads |
| Assistant | 105 | Questions, refusals, number check, unsafe SQL, read-only access |
| Documents | 29 | Exports, workbooks, slides, links in the documentation, data dictionary |
| Power BI | 27 | Schemas, columns, relationships, measures, layout |
| Browser and Python give the same results | 1 | Simulator and business case |
| Browser calculations | 69 | Formats, simulator, business case |
| Browser tests | 122 | Pages, filters, simulator, workflows, buttons, static demo |

## 2. One number everywhere

A metric is defined once in SQL. The checks calculate it again in a second way or read it back from the finished product:

| Source | Net sales, last 12 months | How it is compared |
| --- | --- | --- |
| Order files, calculated in pandas | $198.8M | Reference |
| PostgreSQL | $198.8M | Equal to the cent, for five combinations of period and filters |
| Web page | $198.8M | Text on the page against the API |
| Excel, PowerPoint, PDF | $198.8M | Read from the finished file |
| Power BI measures (run in Excel's DAX engine) | $198.8M | 2,047 values, 0 different |
| README | – | Numbers in the table of questions against the assistant |

The price simulator and the EcoShield case exist three times: in Python, in the browser and as Excel formulas. Tests
change prices, costs, volumes and discounts at random, let Excel recalculate, and compare the results.

## 3. Data

Nineteen checks run on every build. If one fails, the pipeline stops and no document is written.

- **Size:** 500,000 order lines, 50 products, 2,000 customers, 150 distributors, 50 states, 5 channels.
- **Order lines:** no product twice in one order; list price × quantity = gross sales; gross sales − discounts = invoiced
  sales, on every line.
- **Joins:** one mart row for each order line; net sales and contribution are the same in the dashboard table and in the
  source tables ($1,132,511,036.36 and $363,869,014.24 since 2021).
- **Rebates:** the amounts booked on orders equal the statement of each partner in each quarter.
- **Stock:** opening + received − shipped = closing, and closing = next opening.
- **Returns:** never larger than the order line, never before it.
- **Public data:** 50 states in every month, every series up to date, every row with a source.

The generated business follows its own rules, so the tests also check whether demand moves with the permits and whether
the same seed gives the same data. The generator gave identical results on Windows and in a WebAssembly build of Python.

## 4. Formulas and models

**Planted effects.** The generator hides known effects in the data. The analysis does not read them, and the tests
compare: 12 of 12 distributors with excessive discounts, 70 of 70 listing errors, all overpaid rebates. The true price
elasticity lies inside the 95% range for 6 of 7 product families. [All results](methodology.md#3-the-synthetic-business)

**Forecast.** The tests change demand after the forecast date and check that no input moves. They also check that each
public number is used only after its publication, that all models forecast the same months, and that the chosen model is
the best one on the validation months only. Scores are calculated again from the stored predictions.

| | Validation | Untouched test year |
| --- | --- | --- |
| Chosen model (average of three), WAPE | 6.7% | 6.6% |
| Same month of last year, WAPE | 8.2% | 7.1% |
| Months inside the 80% range | – | 82% |
| Months inside the 95% range | – | 100% |
| Bias of the total | – | +3.0% |

The gain over last year's numbers is small, and with one month less data another model wins. The forecast page and the
documents say so.

## 5. Assistant

- All suggested questions, and differently worded ones, must reach the right analysis.
- The numbers in every built-in answer must exist in its table or chart.
- A simulated language model gave an invented number, refused, stopped too early, sent an invalid request, and lost the
  network. Each time the built-in answer was shown.
- Unsafe SQL is refused: changes, several statements, system tables, file functions, hidden commands (30 examples). The
  database refuses to write even if this check is bypassed.
- Questions about real company results or market shares are refused.

## 6. Web application

- **All 13 pages** open on a desktop, in light and dark mode, and on a phone, without an error or a warning in the
  console, without sideways scrolling or cut labels, and with readable contrast.
- **All filters**, alone and together, and an empty result: the page shows the same numbers as the database.
- **All controls:** one test uses every tab, switch, list and table button of each page. Others check the result of
  sliders, drill-down, sorting, searching, CSV files, tables behind charts, and the keyboard.
- **Workflows:** correct a product listing, move a launch task forward, ask a question, create each export.
- **Problems:** a slow or failing server shows a message and a button to try again.

## 7. Documents and Power BI

- **Excel:** Microsoft Excel recalculated every workbook. No formula error, and no value differs from the one stored by
  Python (`tools/check_workbooks.py`). Changed inputs give the same results as the application
  (`tools/check_models.py`).
- **PowerPoint:** the files are valid under the Office Open XML schemas, charts can be edited, no text leaves its box,
  and every slide was looked at.
- **PDF:** every page was looked at.
- **Power BI:** Excel's engine ran all 19 queries and 79 measures; the project files are valid under Microsoft's
  schemas. [Details](../powerbi/README.md#what-was-tested-and-what-was-not)
- **Dates:** the tests that depend on the day also passed with a date in March 2027 or June 2028.

## 8. Fresh installation

A Git copy without generated files, web pages and database was built with the commands of the [README](../README.md),
and all tests passed on it. All documents had the same content as the ones in this repository. The Python packages were
already on the computer, in the pinned versions.

[GitHub Actions](../.github/workflows/ci.yml) repeats this after every change, on a new Linux computer with a normal
PostgreSQL 19 server. It installs the pinned packages for Python 3.12 and 3.13, builds data, database and documents from
nothing, runs all tests, and starts the Docker version. The first run, on December 31, 2026, passed without a correction.
[A second workflow](../.github/workflows/demo.yml) records the live demo, tests it in a browser and publishes it.

[The monthly workflow](../.github/workflows/monthly.yml) downloaded the public data again and trained all models with the
native packages. The saved forecasts come from WebAssembly builds of Prophet and XGBoost. Both runs start from the same
demand, choose the same method and differ by 0.2% in the forecast. The error in the test year is 6.5% there and 6.6%
here. XGBoost differs most, by 1.4%.

What makes it repeatable: a fixed seed, pinned versions (`constraints.txt`, `package-lock.json`), saved public data in
`data/real`, and saved forecasts in `data/results`.

## 9. Mistakes these checks found

A few examples, all corrected:

| Mistake | Found by |
| --- | --- |
| Growth over all years compared 71 months with 59 | Comparison of Excel with the application |
| One construction indicator was missing at the newest forecast date, and XGBoost used the gap without a warning. The corrected forecast for the year is 3% lower | Test that every forecast date has all indicators |
| In the launch tracker, a delay did not move tasks that wait for several others | Random delays, recalculated by Excel |
| The rebate model paid $3.08M, the statements said $2.41M: a contract rule was missing | Model against statements |
| The good and the bad value for the unit cost of EcoShield were swapped | Looking at the sensitivity chart |
| The launch page showed tomorrow's date in the evening | Test with another date |
| Two due dates in the presentation were on a weekend | Looking at every slide |

## 10. Not tested

- **Power BI Desktop** was not available. The report pages are valid files, but nobody has opened them yet.
- **A real language model** has not been called. The connection was tested with a simulated one.
- **Real users** have not tried the application.
