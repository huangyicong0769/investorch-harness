"""Keep Agent approval and tool descriptions at the SDK boundary."""

from __future__ import annotations

import math
from typing import Any, Literal

from agents import RunContextWrapper
from investorch.api import AsyncClient, BacktestOverrides

from investorch_harness.context import AgentContext
from investorch_harness.tools.errors import tool


@tool
async def inspect_rqalpha_data(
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
    return await AsyncClient(root=context.context.config.root).backtests.inspect(symbols)


@tool(needs_approval=True)
async def run_backtest(
    context: RunContextWrapper[AgentContext],
    strategy_path: str,
    start_date: str,
    end_date: str,
    initial_cash: float | None = None,
    benchmark: str | None = None,
    parameters: BacktestOverrides | None = None,
    detach: bool = False,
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

        detach: Submit and return the run ID immediately. Keep this ID to check the task from any Session on this Root.

    Returns:
        With detach, the run ID and current task status. Otherwise, engine metadata, requested parameters in runtime, initialized settings and fee models in engine_runtime, summary and Workspace-relative artifacts. Check the RQAlpha environment, warnings and actual fills for overrides. diagnostics contains execution status, warning_count, error_count and a native warning/error preview bounded by backtest.max_log_preview_chars; preview_truncated signals more content in artifacts.execution_log. Execution completion alone does not establish strategy correctness. Inspect the log by date or instrument when holdings or fills differ from targets.
    """
    config = context.context.config
    initial_cash, parameters = config.backtest_inputs(initial_cash, parameters)
    backtests = AsyncClient(root=config.root).backtests
    execute = backtests.submit if detach else backtests.run
    return await execute(
        strategy_path=strategy_path,
        start_date=start_date,
        end_date=end_date,
        initial_cash=initial_cash,
        benchmark=benchmark,
        parameters=parameters,
    )


@tool
async def get_core_status(context: RunContextWrapper[AgentContext]) -> dict[str, Any]:
    """Check the local Core client, running service and Worker queue without starting a service."""
    return await AsyncClient(root=context.context.config.root).service.status()


@tool
async def get_backtest(
    context: RunContextWrapper[AgentContext],
    action: Literal["list", "status", "wait", "show"],
    run_id: str | None = None,
    timeout: float | None = None,
) -> dict[str, Any]:
    """
    Check a backtest submitted on this Root. Reading a saved result never executes the strategy.

    Args:
        action: List tasks, check status, wait for a terminal state or show saved results and diagnostics.
        run_id: Required except for list. Use list to recover a lost submission receipt before retrying.
        timeout: Optional positive seconds for wait only. Ending a wait leaves the task running.
    """
    if timeout is not None and (action != "wait" or not math.isfinite(timeout) or timeout <= 0):
        raise ValueError("Only wait accepts a timeout. Use positive finite seconds.")
    backtests = AsyncClient(root=context.context.config.root).backtests
    if action == "list":
        if run_id is not None:
            raise ValueError("Omit run_id when listing tasks.")
        return await backtests.list()
    if not run_id:
        raise ValueError("Provide the run_id returned by run_backtest.")
    if action == "wait":
        return await backtests.wait(run_id, timeout=timeout)
    if action == "status":
        return await backtests.status(run_id)
    return await backtests.show(run_id)


@tool(needs_approval=True)
async def cancel_backtest(context: RunContextWrapper[AgentContext], run_id: str) -> dict[str, Any]:
    """
    Explicitly cancel a queued or running backtest on this Root, subject to approval.

    Args:
        run_id: Exact task ID the user wants to cancel. Other Sessions may share the service.
    """
    return await AsyncClient(root=context.context.config.root).backtests.cancel(run_id)
