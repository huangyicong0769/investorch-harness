# Compare 20-day and 60-day momentum

Compare [momentum20.py](../assets/momentum20.py) and [momentum60.py](../assets/momentum60.py) over 2025 at CNY 100,000 initial cash. Use `000300.XSHG` as a benchmark, the fixed pair `600000.XSHG` and `000001.XSHE`, monthly rebalancing and the current trading costs. See [the operation guide](operations.md) for the execution steps.

## Inspect the study

1. Compare the two source files. Only the two window lengths and their checks should vary. They request 21 and 61 completed closes with `skip_suspended=False`. Each computes `last / first - 1` before trading. The larger score wins, with ties resolved by the stock ID in the tuple comparison. The target weight is 95% for a positive winner, otherwise cash.
2. Check the exact bar ranges for both instruments and the benchmark. Confirm at least 61 previous trading observations for the 60-day case. First and last dates alone leave interior gaps unknown. An unavailable symbol, an unsupported data mode or a failed history-length check blocks the corresponding formal case. Keep any diagnostic variant separate.
3. Confirm the execution assumptions. The examples inherit current defaults separately for each invocation. Compare all 15 effective controls after both runs. An intervening settings change can invalidate the pair.
4. Copy the reviewed sources into a fresh workspace study directory. Never overwrite an existing study or modify either working source during a run.

## Verify each run

Run the 20-day case first. Locate `request.json`, `strategy.py`, `diagnostics.json`, `summary.json` and `execution.log` from the returned artifact map. Compare the saved source's SHA-256 with `request.strategy_sha256` and the reviewed input. Check the engine, source, dates, cash, benchmark and all effective parameters against the request. Then check behavior before running the second case.

| Evidence | Check |
| --- | --- |
| First monthly rebalance | Recompute both scores with the preceding completed closes. Verify the selected target and current daily bar matching assumption. |
| `stock_positions.csv` | Count positive holdings and inspect quantities, weights and transitions after each rebalance. |
| `trades.csv` and `execution.log` | Match fills and any emitted rejection messages by date and instrument. Missing fills alone cannot prove why an order failed. |
| `stock_account.csv` and `portfolio.csv` | Reconcile costs, cash, market value and NAV. Check the first day's fees as well as subsequent changes. |
| `benchmark_portfolio.csv` | Confirm a matching interval and return boundary. |

The strategies query both actual positions at each monthly rebalance, retrying unwanted holdings then. A blocked sale can leave both stocks held. Check subsequent attempts before concluding that the strategy forgot a position. If the native log omits a material reason, preserve that uncertainty and use a bounded diagnostic variant.

Run the 60-day case with the same settings and repeat these checks. Record run ID, source hash, actual fill count, total return, maximum drawdown, residual holdings and any unresolved deviation per row. Two equal NAV series can arise from different windows selecting the same portfolio. Check the signals and fills before explaining a result.

## Interpret the pair

For a numerical illustration, suppose the two CAGRs were 8% and 6%. The difference is 2 percentage points. The geometric annual relative return is `1.08 / 1.06 - 1`, or about 1.89%. Use the actual saved results in the report and state the annualization convention. A fixed two-stock comparison cannot establish a historical index-constituent result.

For a separate cost scenario, these overrides set zero slippage, zero minimum commission, a stock commission rate of `0.0008 × 0.375 = 0.0003` and a fixed stamp-tax rate. The remaining controls inherit their defaults. Keep the same settings across paired horizons unless costs are the variable under test.

```json
{"stock_t1":null,"dividend_reinvestment":null,"dividend_tax_enabled":null,"capital_gain_tax_rate":null,"validate_price":null,"matching_type":null,"price_limit":null,"volume_limit":null,"inactive_limit":null,"slippage_model":null,"slippage":0,"stock_min_commission":0,"stock_commission_multiplier":0.375,"tax_multiplier":null,"pit_tax":false}
```
