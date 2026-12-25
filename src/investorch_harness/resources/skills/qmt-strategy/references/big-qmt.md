# Big QMT API and timing reference

The upstream notes used the vendor's built-in Python documentation on 2026-09-26. Broker builds can lag the manual. Check the target client before choosing optional functions.

## Lifecycle and state

QMT injects `ContextInfo` into `init` and `handlebar`. Do not instantiate a substitute or import RQAlpha callbacks. Historical processing traverses bars, while a forming live bar can cause repeated calls. `is_last_bar()` identifies the latest bar. A callback can repeat before that bar completes. ContextInfo state has platform-specific bar commit behavior. Ordinary Python state and persisted files also need explicit restart semantics. Define what counts as the same observation, such as the symbol, completed bar and cutoff. Suppress repeated successful callbacks. A process restart can reset in-memory flags. See the [vendor lifecycle guide](https://docs.thinktrader.net/pages/5d9ffa/) and [vendor FAQ](https://dict.thinktrader.net/innerApi/question_answer.html).

## Data

`ContextInfo.get_market_data_ex(fields=[], stock_code=[], period='follow', start_time='', end_time='', count=-1, dividend_type='follow', fill_data=True, subscribe=True)` returns a symbol-keyed mapping. Explicitly choose `1d` or the required minute period, a historical cutoff, adjustment, and fill behavior. `subscribe=False` reads local history without subscribing. An empty end time can reach latest data, so bind historical queries to the simulated bar time. `ContextInfo.get_full_tick` supplies current snapshots. Use the historical query for time series. Document the required local data before handing off. See the [vendor market-data API](https://dict.thinktrader.net/innerApi/data_function.html).

## Review checklist

- Confirm whether the signal uses a completed bar or deliberately watches a forming bar. Check warmup, stale data and session-end behavior.
- Log observations locally. Keep the example independent of the account, broker connection and order APIs.
- Check repeated callbacks, missing history and restarts. An observation after a restart may repeat an earlier result.
- Keep imports compatible with the target embedded Python. A syntax check with another interpreter and local callback simulation leave the broker build unverified.
- Give the operator the file, expected observations and unresolved checks. Client startup, review and deployment remain manual.
