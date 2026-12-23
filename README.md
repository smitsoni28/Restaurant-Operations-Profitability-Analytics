# Restaurant Operations & Profitability Analytics

**SYNTHETIC DATA** · Calendar year 2025 · EUR

Compare sales, staffing, ingredient waste and contribution across three synthetic restaurant branches. The project forecasts branch-hour demand and uses OR-Tools CP-SAT to compare a forecast-driven roster with a fixed manager roster.

```mermaid
flowchart LR
    A["Python generator"] --> B["Synthetic CSVs"]
    B --> C["PostgreSQL 17"]
    C --> D["Validated analytics views"]
    D --> E["22 SQL analyses"]
    E --> F["Management report"]
    D --> G["Tableau CSVs"]
    D --> H["Excel workbook"]
    D --> I["Orders and items forecast"]
    I --> J["Weekly roster optimization"]
    J --> F
    J --> G
```

## Quickstart

Install Python 3.11 or later and LibreOffice with `soffice` on PATH. Start Docker with Compose for the local PostgreSQL 17 database on `127.0.0.1:5433` using `bi`/`bi`. Set `DATABASE_URL` to an existing PostgreSQL connection to skip Docker.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run.py
pytest -q
```

The first run loads an empty database. Identical data skips loading. If the hash changes or the existing schema predates load tracking, `python run.py --reset` explicitly replaces the `restaurant` schema in one transaction. Run tests with PostgreSQL still running, then stop the local service with `docker compose down`.

## Programmed patterns

- 100,000 orders use branch shares of 39%, 34%, and 27%. Friday–Sunday demand is weighted 1.3×. Lunch and dinner peaks, slower January and February, and a summer and December lift are built into the generator.
- Line counts, quantities, menu mix, prices, food-cost shares, popular lower-margin items, discounts, fees, and higher waste rates for perishables are simulated from configured inputs. Findings that restate these inputs describe the simulation.
- All sites use the same opening, closing, meal-cover and weekend relief rules. Weekly assignments repeat independently of sales. Days off, home roles, cross-training and fixed role wages (€13.90 cashier, €16 cook, €19 manager) are explicit. Labour share and contribution are calculated outcomes.

## Forecast and roster comparison

Fit both the trailing eight-week same-weekday/hour mean and histogram gradient boosting on January–June, then score July–September. Select the lower mean validation WAPE across orders and item units. Refit the winner on January–September and freeze its forecasts for October–December. Test actuals are used only to score forecast error and roster coverage. See the [management report](docs/management_report.md) for validation and test MAE and WAPE.

CP-SAT minimizes wages first and excess staffed hours second. Each forecast hour needs at least one cook and cashier, with one cook per 20 items and one cashier per 12 orders, rounded up. One employee covers one role per hour. The optimizer enforces qualifications, availability, 3–6-hour shifts, one shift per day, 36 hours per employee per week, and a €5,000 weekly branch budget. September shifts in the first holdout week consume the usual weekly limits and budget. December's final week ends at the dataset boundary. Comparisons count only holdout hours. Unsolved weeks remain visible with a solver status and reason. Actuals are used only to score coverage against the resulting rosters.

## KPI definitions

| KPI | Definition |
|---|---|
| Revenue | Quantity × unit price − discount |
| Food cost | Quantity × unit ingredient cost |
| Other cost | 13% of revenue (5% packaging + 8% payment and delivery fees) |
| Labour cost | Hours × fixed hourly wage for the employee's home role |
| Waste cost | Wasted quantity × ingredient unit cost |
| Contribution | Revenue − food cost − other cost − labour cost − waste cost |
| Contribution margin | Contribution ÷ revenue |
| Product margin | (Revenue − food cost − other cost) ÷ revenue |
| Average order value | Revenue ÷ distinct orders |
| Food % and labour % | Respective cost ÷ revenue |
| Sales per labour hour | Revenue ÷ labour hours |

## Folder map

| Path | Contents |
|---|---|
| `src/` | Configuration, synthetic generator, database load and output builders |
| `sql/` | Schema, analytics views, validation and 22 business queries |
| `data/` | Generated base-table CSVs |
| `docs/` | [Data dictionary](docs/data_dictionary.md), [management report](docs/management_report.md), query results, forecast scores, and saved rosters |
| `excel/` | [Analysis workbook](excel/restaurant_analysis.xlsx) with lookup, charts, a PivotTable and a scenario sheet |
| `tableau/` | [Build steps](tableau/BUILD_STEPS.md), connection notes and generated CSVs |
| `tests/` | Reproducibility, analysis and artifact checks |

## Tableau Public

The repository provides extracts and build steps for Tableau Public.

## Limitations

Contribution excludes rent, utilities, taxes and other overheads. Weekly waste is attributed to hourly slots by revenue share. The optimizer uses simulated throughput rules, so its coverage results do not measure queue times. The Scenario sheet treats demand response as an assumption and holds staffed hours and waste constant. Headless LibreOffice recalculates the saved workbook.
