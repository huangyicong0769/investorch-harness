# Backtest tools in InvestOrch Harness

Use `get_config`, `explore`, `edit`, `inspect_rqalpha_data` and `run_backtest` as available. Route edits and execution through the configured approval policy. Never use Shell to bypass a missing capability, a rejection or an unavailable data source.

## Inspect the input

1. Read `backtest.use_cnequity`, `backtest.inspect_max_symbols` and relevant `backtest.*` defaults with `get_config`.
2. In native mode, call `inspect_rqalpha_data` with `symbols=["600000.XSHG","000001.XSHE","000300.XSHG"]` for the [worked study](examples.md). Split requests at the configured limit. Inspect `available`, `symbols`, `exists`, `bar_start`, `bar_end` and `share_transformations`.
3. With the CNEquity overlay the native inspection tool is absent. Use the available data tools and [runtime checks](runtime.md). Report missing coverage before running.

## Run the worked comparison

Use `explore(operation="read")` on `skills/rqalpha-strategy/assets/momentum20.py` and `skills/rqalpha-strategy/assets/momentum60.py`. Use approved `edit(operation="create")` calls to save exact copies in an unused Workspace directory, such as `momentum-example/`. Read both files back before execution.

Submit the following arguments to `run_backtest` for the first study.

```json
{"strategy_path":"momentum-example/momentum20.py","start_date":"2025-01-01","end_date":"2025-12-31","initial_cash":100000,"benchmark":"000300.XSHG","parameters":null}
```

Compare the request in `runtime` with `engine_runtime.config`, `modules`, `stock_cost` and `etf_cost` as described in the [engine checks](runtime.md#engine-checks). Use approved tools to investigate configuration and extension differences. Report inaccessible settings. Inspect `run_id`, `summary`, `diagnostics` and `artifacts`. Use `explore` to read the saved request, strategy, logs and result files by the returned Workspace-relative paths. If the preview was truncated, read the relevant dates in the full execution log. Check holdings and fills using the [example](examples.md). With approval for the comparison, repeat using only the path change to `momentum-example/momentum60.py`. Keep each run ID separate.

When an error contains `Backtest artifacts:`, inspect the supplied paths and record the run ID. Earlier validation errors may have no run directory. For an authorized sensitivity test, change only the intended fields in `parameters`. Keep persistent configuration unchanged.
