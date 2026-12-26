# Backtest tools in InvestOrch Harness

Use the registered Harness tools for the selected instance. Route edits and execution through the configured approval policy. Never use Shell to bypass a missing capability, a rejection or an unavailable data source.

## Check the service and follow a task

Call `get_core_status` to inspect the client, service and queue. A service started in another Shell can outlive that Shell. Confirm the Root, interpreter and versions. Check `backtest.python_executable` with `get_config`. Use an operator-prepared environment with matching Core, RQAlpha and research dependencies. Report a missing or incompatible environment. Changing the interpreter through `update_config` requires authorization and `persist=true`. Compare the next task's `worker` details with the intended environment.

For a long simulation set `detach=true` on the approved `run_backtest` call. Save the Root and `run_id`. To resume from another Session, call `get_backtest` with that ID and action `status`, `wait` or `show`. Use action `list` with a null ID to recover a lost submission receipt. Avoid submitting a duplicate. A wait timeout, Session clear or client exit leaves the task running. Only call `cancel_backtest` for a specific authorized run. Inspect the returned status because it may already have finished.

`QUEUED` and `RUNNING` are active. For `SUCCEEDED` inspect the saved result with `show`. For `FAILED`, `CANCELLED` or `INTERRUPTED` inspect the status and any available artifacts. Report uncertainty after an interruption and obtain authorization before rerunning. Keep ordinary report reviews read-only.

## Inspect the input

1. Read `backtest.use_cnequity`, `backtest.inspect_max_symbols` and relevant `backtest.*` defaults with `get_config`.
2. In native mode, call `inspect_rqalpha_data` with `symbols=["600000.XSHG","000001.XSHE","000300.XSHG"]` for the [worked study](examples.md). Split requests at the configured limit. Inspect `available`, `symbols`, `exists`, `bar_start`, `bar_end` and `share_transformations`.
3. With the CNEquity overlay the native inspection tool is absent. Use the available data tools and [runtime checks](runtime.md). Report missing coverage before running.

## Run the worked comparison

Use `explore(operation="read")` on `skills/rqalpha-strategy/assets/momentum20.py` and `skills/rqalpha-strategy/assets/momentum60.py`. Use approved `edit(operation="create")` calls to save exact copies in an unused Workspace directory, such as `momentum-example/`. Read both files back before execution.

Submit the following arguments to `run_backtest` for the first study.

```json
{"strategy_path":"momentum-example/momentum20.py","start_date":"2025-01-01","end_date":"2025-12-31","initial_cash":100000,"benchmark":"000300.XSHG","parameters":null,"detach":false}
```

Compare the request in `runtime` with `engine_runtime.config`, `modules`, `stock_cost` and `etf_cost` as described in the [engine checks](runtime.md#engine-checks). Use approved tools to investigate configuration and extension differences. Report inaccessible settings. Inspect `run_id`, `summary`, `diagnostics` and `artifacts`. Use `explore` to read the saved request, strategy, logs and result files by the returned Workspace-relative paths. If the preview was truncated, read the relevant dates in the full execution log. Check holdings and fills using the [example](examples.md). With approval for the comparison, repeat using only the path change to `momentum-example/momentum60.py`. Keep each run ID separate.

When an error contains `Backtest artifacts:`, inspect the supplied paths and record the run ID. Earlier validation errors may have no run directory. For an authorized sensitivity test, change only the intended fields in `parameters`. Keep persistent configuration unchanged.
