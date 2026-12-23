# Restaurant operations | 2025

**SYNTHETIC DATA** · EUR · Contribution excludes overheads.

| Revenue | Orders | Avg. order | Food % | Labour % | Waste | Contribution | Margin | Sales/labour hr |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| €2,401,466 | 100,000 | €24.01 | 32.0% | 24.5% | €82,164 | €651,412 | 27.1% | €62 |

## Holdout forecast and rosters

Both candidates train on January–June. The lower mean WAPE across orders and items in July–September selects the model. The winner refits on January–September and forecasts October–December. Test actuals are used only to score forecast error and roster coverage.

| Period | Model | Target | MAE | WAPE | Selected |
|---|---|---|---:|---:|---|
| Validation | eight week mean | orders | 2.57 | 28.1% | Yes |
| Validation | eight week mean | items | 10.77 | 30.2% | Yes |
| Validation | hist gradient boosting | orders | 2.61 | 28.6% |  |
| Validation | hist gradient boosting | items | 10.84 | 30.4% |  |
| Test | eight week mean | orders | 2.50 | 29.5% | Yes |
| Test | eight week mean | items | 10.75 | 32.3% | Yes |

| Roster | Branch-weeks | Cost | Paid hours | Forecast gap hours | Actual gap hours |
|---|---:|---:|---:|---:|---:|
| Baseline (all) | 42 | €148,012 | 9,726 | 1,747 | 1,700 |
| Baseline (matched) | 16 | €52,175 | 3,428 | 677 | 610 |
| Optimized (matched) | 16 | €60,309 | 3,981 | 0 | 273 |

Baseline passed shift, qualification, availability, hour-limit and budget checks in 42/42 branch-weeks. It met forecast coverage in 0/42. CP-SAT proved optimality in 0/16 solved branch-weeks. A gap hour is one missing worker in a specific role and hour. Actuals are used only for scoring.

- Branch A, week of 2025-09-29. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch A, week of 2025-10-06. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch A, week of 2025-10-13. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch A, week of 2025-10-20. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch A, week of 2025-10-27. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch A, week of 2025-11-03. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch A, week of 2025-11-10. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch A, week of 2025-11-17. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch A, week of 2025-11-24. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch A, week of 2025-12-01. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch A, week of 2025-12-08. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch A, week of 2025-12-15. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch A, week of 2025-12-22. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch C, week of 2025-09-29. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch C, week of 2025-10-06. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch C, week of 2025-10-13. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch C, week of 2025-10-20. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch C, week of 2025-10-27. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch C, week of 2025-11-03. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch C, week of 2025-11-10. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch C, week of 2025-11-17. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch C, week of 2025-11-24. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch C, week of 2025-12-01. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch C, week of 2025-12-08. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch C, week of 2025-12-15. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.
- Branch C, week of 2025-12-22. INFEASIBLE. forecast coverage with available qualified staff and legal shifts.

## Recommendations

1. **Staffing**. Use the 16 matched branch-weeks to plan a prospective roster trial. The change in holdout labour cost was €8,134 with -337 actual gap hours. Track paid hours and service gaps before rollout.

2. **Pricing**. Steak Plate Meals sold 18,822 units at 41.7% margin versus 55.0% for the menu. Trial a 5% net price increase. Estimated €10,486/year at flat volume or €4,942/year at 5% lower volume, with food cost per unit and the fee rate steady. Track units, net price and product margin.

3. **Waste**. Beef accounted for €19,730 in waste (24.0% of total). Trial smaller prep batches. Estimated €2,960/year if ingredient waste cost falls 15% at current purchase prices. Track discarded quantity and stockouts.

4. **Weakest branch**. Branch C ranked last at €137,312 contribution (21.3%). Labour was 30.3% of sales versus 24.5% chain-wide under the fixed roster rules. Branch order shares were programmed. Review future service and contribution with the site manager.

5. **Quiet-day promotion**. The programmed weekday/weekend demand profile produced an average of 242 orders on Wednesday, the lowest simulated weekday average. Trial a Wednesday offer against comparable dates. Estimated €7,759/year assuming 5% more sales at the current sales margin, offer spend of 5% of incremental revenue, and steady labour and waste. Measure incremental orders and contribution after offer spend.
