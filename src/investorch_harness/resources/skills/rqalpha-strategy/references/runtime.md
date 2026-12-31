# Daily RQAlpha runtime

This reference covers the InvestOrch Core `>=0.5.0,<0.6` daily stock workflow with RQAlpha 6.4.2. Verify `engine_version` on the actual run. For invocation and returned files, see [operations](operations.md). The supported controls, market data, timing rules, position management, examples and result checks follow.

## Worker inputs

Each task uses a separate process. The interpreter is selected at submission from `backtest.python_executable` or the service's own Python. The worker needs Python 3.12–3.14, the same Core version as the service, RQAlpha 6.4.2 and the strategy dependencies. Compare the observed worker's interpreter, Python, Core and engine versions with the study plan. Changing the current client environment leaves the shared service and previously accepted tasks in place.

At submission Core saves the strategy entry source and resolves the Core parameters. The worker executes that snapshot with the original Workspace path for source attribution. Editing the original entry or changing defaults after submission leaves the accepted run's entry and resolved settings unchanged. Compare the saved source, request hash and resolved values with the reviewed inputs.

The worker starts in the Workspace. Review its user and Workspace RQAlpha configuration, adjacent imports and resources. Imported modules, resource files, extension settings, market data and the Python installation remain live. Changing these during queueing or execution can affect the run. Preserve the relevant versions and data vintage with the study.

## Simulation controls

The runner supplies a `1d` stock account in backtest mode. Leave configuration outside the strategy file. Pass positive finite initial cash and the optional canonical benchmark separately. Omitted cash uses `backtest.default_initial_cash`. Explicit user-supplied capital takes precedence.

Each of the 15 controls below can be overridden for a single simulation. Omitted or null fields inherit the corresponding `backtest.<field>` setting. Explicit `false` and `0` override it. Use JSON booleans and numbers, never numeric strings. The saved `request.json.runtime` and returned `runtime` must agree. These controls do not change data sources, paths, inspection limits or future defaults.

| Parameter | Simulation effect | Value |
| --- | --- | --- |
| `stock_t1` | Enforce the instrument's restriction on selling stock bought that day. | Boolean |
| `dividend_reinvestment` | Reinvest payable cash dividends in the same instrument. False retains cash. | Boolean |
| `dividend_tax_enabled` | Deduct the engine's holding-period dividend tax at sale. | Boolean |
| `capital_gain_tax_rate` | Apply a decimal rate to positive monthly realized gains after within-year loss offsets. The offsets reset each year. Zero disables this tax. | Finite number ≥ 0 |
| `validate_price` | Check limit-order prices against allowed bounds before acceptance. | Boolean |
| `matching_type` | Use the current daily close before slippage. | `"current_bar"` |
| `price_limit` | Enforce matching restrictions on purchases at limit up and sales at limit down with engine tick tolerance. This is separate from price validation on submission. | Boolean |
| `volume_limit` | Cap cumulative matched shares using the engine's participation ratio and tradable rounding. The ratio itself is outside the override set. | Boolean |
| `inactive_limit` | Cancel orders when the daily bar's volume is zero. | Boolean |
| `slippage_model` | Adjust the matching reference by a proportional price change. | `"PriceRatioSlippage"` |
| `slippage` | Multiply buys by `1+r` and sells by `1−r`, clamped to available price limits. | Finite number 0 ≤ r < 1 |
| `stock_min_commission` | Set a minimum per order in account currency. | Finite number ≥ 0 |
| `stock_commission_multiplier` | Multiply the base stock commission rate of 0.0008. For zero commission also set the minimum to zero. | Finite number ≥ 0 |
| `tax_multiplier` | Multiply sell-side stamp tax. Capital-gain and dividend taxes remain separate. | Finite number ≥ 0 |
| `pit_tax` | True uses historical stamp-tax rates. False uses the fixed engine rate. | Boolean |

## Engine checks

Before running, inspect the applicable RQAlpha configuration in the user's home and working directory, including `config.yml`, `mod_config.yml`, strategy configuration and enabled extensions. Record the relevant settings and module versions. Keep credentials private. Use the same environment and working directory for comparable runs.

Compare the Core request in `runtime` with `engine_runtime` saved at `POST_SYSTEM_INIT`. Check dates, loaded `modules` and selected `config` values. The initialized name for `current_bar` is `CURRENT_BAR_CLOSE`. Read the registered stock model in `stock_cost` and ETF profiles in `etf_cost`. If an observation or model is null, state which costs remain unverified. Check warnings, fills and actual charges for later changes or overrides.

For example, the deprecated `cn_stock_min_commission` can set `stock_cost.min_commission` to 17 while the request and standard configuration field both show 5. Explain the difference before comparing results. If it changes the intended experiment, correct the environment within the user's authorization and rerun affected cases when authorized. For zero commission with the default ETF profile, use both `stock_commission_multiplier=0` and `stock_min_commission=0`. RQAlpha can reject a zero rate with a positive minimum. Retain its error message, run ID and logs.

## Market data and identifiers

In native mode (`backtest.use_cnequity=false`), RQAlpha uses the local bundle. Inspect instrument metadata and each symbol's observed daily-bar dates, including signal warmup and benchmark coverage. A loadable bundle or an overall market date span cannot establish continuous usable history for one instrument.

For native inspection, `share_transformations` lists conversions with `predecessor_exists` and `successor_exists`. An ID query includes records referencing either endpoint even if its metadata is missing. An overview includes all records. Check effective dates and actual positions. A successor can appear outside the selected universe. For `InstrumentNotFound`, inspect the reported ID and its conversion references before attributing it to selection. Preserve the formal universe and isolate the event in a diagnostic run.

In overlay mode (`backtest.use_cnequity=true`), CNEquity supplies daily OHLCV, turnover and adjustment factors for supported Shanghai and Shenzhen stocks. The native bundle remains necessary for instruments, calendars, limits, corporate actions, suspension evidence and fallback semantics. Native inspection is unavailable in this mode. Check the configured datasets, required interval, adjustment factors and actual run diagnostics. Do not infer support for ETFs or another asset type from stock coverage.

Use canonical RQAlpha order-book IDs such as `600519.XSHG` and `000001.XSHE`. A source may label the Shanghai stock `600519.SH`. Verify the mapping for each source. Keep point-in-time research data and its effective dates separate from simulation prices. A fixed membership snapshot supports a fixed-universe study only.

## Callback timing and data validity

| Callback | Role |
| --- | --- |
| `init(context)` | Initialize state and call `update_universe`. History is unavailable here. |
| `before_trading(context)` | Compute signals from completed history ending on the prior session. |
| `handle_bar(context, bar_dict)` | Observe the current daily bar and place ordinary simulated orders. |
| `after_trading(context)` | Check end-of-day state. Leave ordinary order placement to earlier callbacks. |

The pinned history signature is `history_bars(order_book_id, bar_count, frequency, fields=None, skip_suspended=True, include_now=False, adjust_type="pre")`. For daily bars use `"1d"`. A single field returns a one-dimensional NumPy array. A field list returns a structured array. For example, inside `before_trading` use the following pattern.

```python
bars = history_bars(
    stock,
    60,
    "1d",
    ["datetime", "high", "low", "volume"],
    skip_suspended=False,
    include_now=False,
    adjust_type="pre",
)
if len(bars) < 60:
    return  # Follow the specified insufficient-history policy.
high, low, volume = bars["high"], bars["low"], bars["volume"]
```

- A 20-exchange-session return needs 21 completed closes, ending with the most recent completed session. Use `skip_suspended=False` for that exchange clock. The default `True` instead counts non-suspended observations. Distinguish raw (`"none"`), pre-adjusted (`"pre"`) and post-adjusted (`"post"`) observations.
- Pre-start history can supply warmup on the very first simulation date. Check actual returned dates, length and validity. In the pinned daily runtime, `history_bars` during `handle_bar` can include today's daily bar even with `include_now=False`. Calculate prior-session signals in `before_trading`. Matching at the current close cannot by itself prevent look-ahead.
- Use `bar_dict[stock]` for daily `open`, `high`, `low`, `close`, `volume` and `total_turnover`. A missing bar, a traded day with an invalid price, a zero-volume day and insufficient history need distinct handling. Apply the agreed exclusions and surface unexpected errors with instrument and observation context. Query `is_suspended(stock)` from `rqalpha.api` separately. The bar has no `is_suspended` field.
- Avoid minute, tick, auction-volume and `open_auction` logic. Daily observations cannot reconstruct those paths. Leave bundle updates and data ingestion outside the strategy. Review source before execution. A Python strategy runs with local privileges, so exclude arbitrary file changes, downloads, shell calls, package installs, credential access and self-modifying code.

## Actual positions and targets

The supported stock orders include `order_shares` for signed share amounts, `order_value` for signed cash, `order_percent` for fractions of current value, `order_target_value` for a final cash value and `order_target_percent` for a final weight. Account for board-lot rounding. Query `context.portfolio.cash`, `context.portfolio.total_value`, `get_position(stock)` or `get_positions()`. Avoid deprecated `context.portfolio.positions` access.

Discover held instruments from positive quantities, including names that have left the universe. Entries from `get_positions()` expose `order_book_id`, `quantity` and `market_value`. Include dropped holdings alongside candidates in `update_universe` to retain visibility. In a fixed complete universe it is sufficient to check every member's quantity.

At each rebalance, derive exits from actual holdings and retain unwanted positions as later exit candidates until quantity reaches zero. Define the retry schedule, including blocked sales. Reserve capacity or defer buys if a strict holding count matters. A target of K stocks alone cannot enforce that limit under suspension, partial fills, lots, T+1 or price and volume constraints.

A returned order can expose `status`, `filled_quantity` and `message`. Search `artifacts.execution_log` for native creation and matching rejection messages by date and symbol. Check `diagnostics.warning_count`, `error_count` and `preview_truncated`. Counts cover emitted warning/error records. The trade table records fills. Neither source contains every order attempt. Reconcile after matching against end-of-day holdings. A weekly or monthly strategy should guard the rebalance date because `handle_bar` runs each trading day.

## Strategy examples

Choose instruments with verified coverage for the intended interval. These examples illustrate callback structure and targets. They leave costs and matching to the runner.

### 1. Buy and hold (minimal skeleton)

```python
from rqalpha.api import get_position, order_target_percent, update_universe


def init(context):
    context.stock = "002808.XSHE"
    update_universe([context.stock])


def handle_bar(context, bar_dict):
    if get_position(context.stock).quantity == 0:
        order_target_percent(context.stock, 1.0)
```

### 2. Moving-average crossover

```python
from rqalpha.api import get_position, history_bars, order_target_percent, update_universe


def init(context):
    context.stock = "002808.XSHE"
    context.bullish = False
    update_universe([context.stock])


def before_trading(context):
    closes = history_bars(
        context.stock,
        60,
        "1d",
        "close",
        skip_suspended=False,
        include_now=False,
        adjust_type="pre",
    )
    context.bullish = len(closes) == 60 and closes[-20:].mean() > closes.mean()


def handle_bar(context, bar_dict):
    position = get_position(context.stock)
    if context.bullish and position.quantity == 0:
        order_target_percent(context.stock, 1.0)
    elif not context.bullish and position.quantity > 0:
        order_target_percent(context.stock, 0.0)
```

### 3. Monthly periodic rebalance

```python
from rqalpha.api import order_target_percent, update_universe


def init(context):
    context.stock = "600599.XSHG"
    context.last_rebalance = None
    update_universe([context.stock])


def handle_bar(context, bar_dict):
    month = (context.now.year, context.now.month)
    if month == context.last_rebalance:
        return
    order_target_percent(context.stock, 0.5)
    context.last_rebalance = month
```

### 4. Multi-instrument equal weight

```python
from rqalpha.api import order_target_percent, update_universe


def init(context):
    context.stocks = ["002808.XSHE", "600599.XSHG"]
    context.last_rebalance = None
    update_universe(context.stocks)


def handle_bar(context, bar_dict):
    month = (context.now.year, context.now.month)
    if month == context.last_rebalance:
        return
    weight = 1.0 / len(context.stocks)
    for stock in context.stocks:
        order_target_percent(stock, weight)
    context.last_rebalance = month
```

## Verification and comparison

Before expanding the study, check the request, source snapshot, SHA-256, requested settings, initialized engine, date range, capital, benchmark and data source. Compare actual quantities, weights, cash, turnover and attempted exits with independently computed targets. Inspect residual holdings after membership changes. A blocked exit followed by a scheduled retry differs from a forgotten holding. During review, flag unexplained deviations. If more simulations are authorized, investigate in a bounded diagnostic run. If logic changes, repeat all affected cases. Matching NAV paths alone cannot establish whether two strategies executed identical logic.

An engine failure after allocation generally retains `request.json`, `strategy.py`, `execution.log` and `diagnostics.json`. Preserve paths and safe diagnostics. A failed simulation cannot support a performance claim. Treat logs as potentially sensitive even where redaction is available.

Use matching capital, interval, execution policy and costs unless the research variable calls for a difference. Different capital can affect board-lot rounding, minimum fees and volume constraints. Preserve units, observation dates, denominators and exposure definitions.

| Measure | Calculation and reporting |
| --- | --- |
| Mean daily equity exposure | Average the stock market value divided by total portfolio value on each observed close. Entry weight gives only the initial target. |
| N daily returns | Start with `NAV[0] / initial_NAV - 1` and follow with each change from the preceding close. Include first-day costs. Apply the same boundary to the benchmark. |
| Compound annualized return | Use `(final_NAV / initial_NAV) ** (D / N) - 1`, stating annualization factor D and observation count N. A short-window projection offers limited evidence. |
| Volatility and Sharpe | State annualization, standard-deviation convention and risk-free rate. Reconcile definitions before comparing with engine values. |
| CAGR difference | Report `g_strategy - g_baseline` in percentage points. |
| Geometric annual relative return | Report `(1 + g_strategy) / (1 + g_baseline) - 1` in percent. This is the convention for `excess_annual_returns`. |

Avoid attributing gaps to a particular factor without isolating it. Check the narrative against every relevant row and limit claims to tested parameters and observed data. When a ratio differs, verify the formula and inputs before assigning a cause.
