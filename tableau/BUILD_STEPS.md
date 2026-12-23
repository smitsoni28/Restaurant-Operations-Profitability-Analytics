# Build in Tableau Public

1. Run `python run.py` and connect each CSV from `tableau/data/` as a separate text data source.
2. Set `date` and `week_start` to Date, `hour` to Number (whole), and monetary measures to EUR.
3. Build a branch scorecard from `hourly.csv`. Sum revenue, labour cost, waste cost and contribution. Divide summed contribution by summed revenue for margin.
4. Build a demand heatmap from `hourly.csv`. Put weekday and hour on the axes, sort weekdays by `weekday_num`, and color by average orders. Add a branch filter.
5. Build forecast lines from `forecast_vs_actual.csv`. Put date and hour on the time axis and actual and forecast measures on a shared axis. Use separate views for orders and item units. Add branch and selected model to the tooltip.
6. Build a weekly roster comparison from `roster_comparison.csv`. Use week and branch to compare baseline and optimized labour cost and paid hours. Compare forecast and actual gap hours in a second view.
7. Display solver status and reason in the roster view. Keep missing optimized metrics empty and show the count of unsolved branch-weeks. Use matched branch-weeks for aggregate comparisons.
8. Add a **SYNTHETIC DATA** label and document that each gap hour is one missing worker in a specific role and hour.
9. Publish manually after checking the extracts. Add the public link and screenshots to `tableau/README.md`.
