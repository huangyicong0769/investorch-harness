"""Keep Agent approval and tool descriptions at the SDK boundary."""

from __future__ import annotations

from typing import Any

from agents import RunContextWrapper
from investorch.api import BacktestOperations, BacktestOverrides

from investorch_harness.context import AgentContext
from investorch_harness.tools.errors import tool


@tool
def inspect_rqalpha_data(
    context: RunContextWrapper[AgentContext],
    symbols: list[str] | None = None,
) -> dict[str, Any]:
    """
    Inspect native RQAlpha metadata, bar coverage and share-conversion references without modifying data.

    Args:
        symbols: Canonical RQAlpha order-book IDs up to the configured inspection limit. Omit for overall stock metadata and all share conversions. A missing ID also matches conversions that reference it.

    Returns:
        Bundle availability, metadata and observed daily-bar ranges. share_transformations preserves source records and reports whether predecessor/successor instrument metadata exists; these flags describe references, not execution validity.
    """
    return BacktestOperations(config=context.context.config.snapshot()).inspect(symbols)


@tool(needs_approval=True)
def run_backtest(
    context: RunContextWrapper[AgentContext],
    strategy_path: str,
    start_date: str,
    end_date: str,
    initial_cash: float | None = None,
    benchmark: str | None = None,
    parameters: BacktestOverrides | None = None,
) -> dict[str, Any]:
    """
    Run a Workspace RQAlpha Python strategy through the configured approval policy.

    The strategy path must be Workspace-relative and dates must use ISO YYYY-MM-DD. An optional benchmark must use its canonical RQAlpha order-book ID. Native execution logs, including original order-rejection reasons, are saved per run. Failed runs retain their request, strategy and log paths in the error feedback. Missing data from the configured backtest source, or a missing required RQAlpha bundle, is reported and is never repaired automatically.

    Args:
        strategy_path: Workspace-relative path to an existing RQAlpha .py strategy.

        start_date: Backtest start date in YYYY-MM-DD format.

        end_date: Backtest end date in YYYY-MM-DD format.

        initial_cash: Positive finite initial stock-account cash. Defaults to backtest.default_initial_cash.

        benchmark: Optional canonical RQAlpha benchmark order-book ID.

        parameters: Single-run simulation and cost overrides. Omitted or null fields inherit application defaults; false and 0 override them. Use these for experiments, and update configuration only when the user asks to change defaults.

    Returns:
        Engine metadata, requested parameters in runtime, initialized settings and fee models in engine_runtime, summary and Workspace-relative artifacts. Check the RQAlpha environment, warnings and actual fills for overrides. diagnostics contains execution status, warning_count, error_count and a native warning/error preview bounded by backtest.max_log_preview_chars; preview_truncated signals more content in artifacts.execution_log. Execution completion alone does not establish strategy correctness. Inspect the log by date or instrument when holdings or fills differ from targets.
    """
    return BacktestOperations(config=context.context.config).run(
        strategy_path=strategy_path,
        start_date=start_date,
        end_date=end_date,
        initial_cash=initial_cash,
        benchmark=benchmark,
        parameters=parameters,
    )
