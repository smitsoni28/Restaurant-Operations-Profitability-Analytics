# Learning guide: Restaurant Operations & Profitability Analytics

This file is for you. Codex does not need it.

## 1. The idea, in kid words
You own 3 burger shops. You want to know: Which shop does best? Which food earns the most? When do we need more helpers? How much food goes in the bin?
You will make a pretend shop diary, store it in an organised cupboard, ask it questions and draw pictures of the answers.

```
Python (make data) → CSV files → PostgreSQL (store, ask) → Tableau (pictures)
                                                        ↘ Excel (tables) → Report (advice)
```

## 2. The tools
| Tool | Like | What it does here | Learn these words |
|---|---|---|---|
| Python | a robot helper | invents data, runs every step | function, DataFrame, random seed |
| pandas / numpy | the robot's calculator | builds and combines tables | groupby, merge |
| PostgreSQL | a filing cabinet | keeps tables that link together | primary key, foreign key |
| SQL | questions to the cabinet | finds the answers | JOIN, GROUP BY, CTE, window function |
| Docker | a lunchbox with the cabinet inside | runs PostgreSQL without installing it | container, image, port |
| Tableau Public | a drawing board | interactive dashboards | dimension, measure, filter |
| Excel | a grid notebook | pivots and lookups | PivotTable, XLOOKUP, SUMIFS |
| Git / GitHub | save points / online shelf | keeps history, shows your work | commit, push |
| pytest | a teacher checking homework | proves the numbers are right | test, assert |

## 3. Setup (once, about 20 minutes)
1. Install Python 3.11+, Git, Docker Desktop and Tableau Desktop Public Edition (free).
2. Make free GitHub and Tableau Public accounts.
3. Create an empty folder `restaurant-operations-bi` and copy `PLAN.md` into it.
4. Start Docker Desktop.

## 4. The one prompt for Codex
```
Read PLAN.md and build the whole project exactly as written. Follow its token-saving rules.
```
Allow it to install packages and run Docker if it asks. Then check it yourself:
```
python -m venv .venv
# Mac/Linux: source .venv/bin/activate     Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run.py
pytest -q
```
If something breaks, send only this plus the last 30 lines of the error:
```
Fix this error. Change only what is needed. Follow PLAN.md.
```

## 5. Learn it, step by step (2 days)
Open the files after Codex finishes. Do the "try it" before reading the next step.

### Day 1 morning: data (`src/generate_data.py`, `config.py`)
- **Idea:** a *seed* makes randomness repeat. Same seed, same shop diary.
- **Try it:** change the seed, run again, see which numbers move. Change it back.
- **Say out loud:** why are Fridays busier in this data? (Because we told it to be. Synthetic data can show your method, not real-world facts.)

### Day 1 afternoon: database and SQL (`schema.sql`, `business_analysis.sql`)
Connect with: `docker compose exec db psql -U bi -d bi`
- **Keys:** a primary key is a name tag. A foreign key points to someone else's name tag.
- **Grain:** what one row means. One row in `order_items` is one product line, not one order.
- **The big trap:** joining sales straight to shifts repeats rows and inflates money. That is why `v_hourly` adds up each side first.
- **Read in this order:** Q01, Q03 (`LAG`), Q04 (window frame), Q08 (running total), Q12 (CTE + median).
- **Try it:** write "top 3 products per branch" yourself using `ROW_NUMBER()`.

### Day 2 morning: Tableau (section 6)
### Day 2 afternoon: Excel, report, GitHub (sections 7–9)

## 6. Tableau, click by click (manual, about 1–2 hours)
Tableau Public Edition reads files, not PostgreSQL, so `run.py` makes two CSVs in `tableau/data/`.

**Connect:** Text file → `sales_lines.csv`. Then Data → New Data Source → `hourly.csv`.

**Calculated fields** (right-click the data pane → Create Calculated Field):

| Data source | Name | Formula |
|---|---|---|
| sales_lines | Food cost % | `SUM([food_cost])/SUM([revenue])` |
| sales_lines | Product margin % | `(SUM([revenue])-SUM([food_cost])-SUM([other_cost]))/SUM([revenue])` |
| sales_lines | Daily demand | `SUM([revenue])/COUNTD([date])` |
| hourly | Labour cost % | `SUM([labour_cost])/SUM([revenue])` |
| hourly | Sales per labour hour | `SUM([revenue])/SUM([labour_hours])` |

A field is dragged to **Columns**, **Rows** or the **Marks** card. That is the whole game.

**Dashboard 1, Management overview**
- 4 number sheets (field on Text): revenue and Food cost % from sales_lines; SUM(contribution) and Labour cost % from hourly.
- Branch chart (hourly): branch on Columns; SUM(revenue) on Rows; drag SUM(contribution) onto the same axis for side-by-side bars.

**Dashboard 2, Staffing and demand**
- Heatmap: weekday on Columns, hour on Rows (make it a discrete dimension), Marks = Square, Daily demand on Color. Order weekdays Mon to Sun.
- Copy the sheet using the hourly source and put Sales per labour hour on Color. Dark busy + very high value means you may need helpers. Very low value means too many.

**Dashboard 3, Menu profitability** (sales_lines)
- Bar: category on Columns, Product margin % on Rows, sorted high to low.
- Scatter: SUM(revenue) on Columns, Product margin % on Rows, product on Detail. Bottom right = sells well, earns little.

**Filters (every dashboard):** add branch, date, weekday, category to Filters → Show Filter → Apply to Worksheets → All Using Related Data Sources.
Category does not exist in `hourly.csv`, because a cook is not paid "per category". Add a text note: "Labour and contribution ignore the category filter."

**Publish:** File → Save to Tableau Public. Everything there is public, which is fine for synthetic data. Paste the link into `README.md` and screenshots into `tableau/`.

## 7. Excel (about 10 minutes)
Open `excel/restaurant_analysis.xlsx` (XLOOKUP needs Microsoft 365 or Excel 2021+).
1. Click inside the table on `Data` → Insert → PivotTable → put it on the `Pivot` sheet.
2. Drag branch to Rows, month to Columns, revenue to Values. Save.
3. Click a formula in `Lookup` and in `Monthly`. XLOOKUP means "find this, bring back that". SUMIFS means "add only the rows that match".

## 8. Read your report
Open `docs/management_report.md`. For each of the five tips, find the SQL query that produced it. If you cannot explain a number, you are not done learning it.

## 9. Put it on GitHub
Create an empty repository named `restaurant-operations-bi`, then:
```
git init
git add .
git commit -m "Restaurant operations BI project"
git branch -M main
git remote add origin https://github.com/YOUR_NAME/restaurant-operations-bi.git
git push -u origin main
```

## 10. Check yourself
1. Why is contribution not net profit? *Rent and other overheads are not taken away.*
2. Why can a best-seller be a problem? *It may keep very little of each euro.*
3. Why aggregate before joining? *To stop rows repeating.*
4. What does "overstaffed" mean here? *Sales per worker hour far below that branch's usual.*
5. What would you need before trusting a price rise? *Real data on how customers react.*

**Interview line:** "I built a reproducible pipeline from data generation to SQL analysis, dashboards and recommendations, using synthetic data."
