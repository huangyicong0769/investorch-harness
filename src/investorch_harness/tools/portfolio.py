"""InvestOrch SDK tools. Public Core contracts validate inputs and shape receipts."""

from __future__ import annotations

from typing import Any, Literal

from agents import RunContextWrapper
from investorch.contracts import portfolio
from investorch.contracts.portfolio import CorrectionReplacement, OpeningPositionInput

from investorch_harness.context import AgentContext
from investorch_harness.tools.errors import tool


@tool
async def list_portfolios(
    context: RunContextWrapper[AgentContext],
    include_archived: bool = False,
) -> dict[str, Any]:
    """List logical Portfolio metadata without holdings or Ledger history; returns metadata summaries.

    Args:
        include_archived: Include archived Portfolios when true. Defaults to false.

    Returns:
        Portfolio metadata summaries, excluding holdings and Ledger entries.
    """
    return await portfolio.list_portfolios(
        context.context.portfolios,
        include_archived=include_archived,
    )


@tool
async def get_portfolio(
    context: RunContextWrapper[AgentContext],
    portfolio_id: str,
) -> dict[str, Any]:
    """Get one Portfolio; returns its metadata and current projected holdings and cash.

    Args:
        portfolio_id: Durable Portfolio identifier.

    Returns:
        Portfolio metadata and its current materialized logical state.
    """
    return await portfolio.get_portfolio(
        context.context.portfolios,
        portfolio_id=portfolio_id,
    )


@tool
async def get_portfolio_ledger(
    context: RunContextWrapper[AgentContext],
    portfolio_id: str,
    limit: int | None = None,
) -> dict[str, Any]:
    """Get recent Ledger history; returns newest entries in audit order with truncation metadata.

    Args:
        portfolio_id: Durable Portfolio identifier.
        limit: Maximum newest entries to return. Null inherits portfolio_tools.default_ledger_limit;
            the upper bound is portfolio_tools.max_ledger_limit. Read effective values with get_config.

    Returns:
        Ledger entries plus total, returned, and has_older pagination metadata.
    """
    return await portfolio.get_portfolio_ledger(
        context.context.portfolios,
        portfolio_id=portfolio_id,
        limit=limit,
        config=context.context.config.snapshot(),
    )


@tool(needs_approval=True)
async def create_portfolio(
    context: RunContextWrapper[AgentContext],
    name: str,
    base_currency: str,
    description: str | None = None,
    strategy_source_path: str | None = None,
    strategy_parameters_json: str | None = None,
) -> dict[str, Any]:
    """Create durable Portfolio metadata without opening state; returns the created metadata.

    Args:
        name: Human-readable Portfolio name.
        base_currency: Single accounting currency for cash, costs, and transaction amounts.
        description: Optional Portfolio description.
        strategy_source_path: Optional strategy source path; supply together with strategy_parameters_json.
        strategy_parameters_json: Optional JSON object string of strategy parameters; supply with strategy_source_path.

    Returns:
        The created durable Portfolio metadata.
    """
    return await portfolio.create_portfolio(
        context.context.portfolios,
        name=name,
        base_currency=base_currency,
        description=description,
        strategy_source_path=strategy_source_path,
        strategy_parameters_json=strategy_parameters_json,
    )


@tool(needs_approval=True)
async def update_portfolio(
    context: RunContextWrapper[AgentContext],
    portfolio_id: str,
    name: str | None = None,
    description: str | None = None,
    clear_description: bool = False,
    strategy_source_path: str | None = None,
    strategy_parameters_json: str | None = None,
    clear_strategy_binding: bool = False,
) -> dict[str, Any]:
    """Update active Portfolio metadata without currency/status changes; returns the updated metadata.

    Args:
        portfolio_id: Durable Portfolio identifier.
        name: New name, or null to leave it unchanged.
        description: New description, or null to leave it unchanged unless clear_description is true.
        clear_description: Clear the description when true; cannot be combined with description.
        strategy_source_path: New strategy source path; supply with strategy_parameters_json.
        strategy_parameters_json: JSON object string of new strategy parameters; supply with strategy_source_path.
        clear_strategy_binding: Clear the strategy binding when true; cannot be combined with strategy fields.

    Returns:
        The updated durable Portfolio metadata.
    """
    return await portfolio.update_portfolio(
        context.context.portfolios,
        portfolio_id=portfolio_id,
        name=name,
        description=description,
        clear_description=clear_description,
        strategy_source_path=strategy_source_path,
        strategy_parameters_json=strategy_parameters_json,
        clear_strategy_binding=clear_strategy_binding,
    )


@tool(needs_approval=True)
async def archive_portfolio(
    context: RunContextWrapper[AgentContext],
    portfolio_id: str,
) -> dict[str, Any]:
    """Archive and freeze a durable Portfolio; returns the archived metadata.

    Args:
        portfolio_id: Durable Portfolio identifier.

    Returns:
        The archived Portfolio metadata.
    """
    return await portfolio.archive_portfolio(
        context.context.portfolios,
        portfolio_id=portfolio_id,
    )


@tool(needs_approval=True)
async def restore_portfolio(
    context: RunContextWrapper[AgentContext],
    portfolio_id: str,
) -> dict[str, Any]:
    """Restore an archived Portfolio for further mutation; returns the restored metadata.

    Args:
        portfolio_id: Durable Portfolio identifier.

    Returns:
        The restored Portfolio metadata.
    """
    return await portfolio.restore_portfolio(
        context.context.portfolios,
        portfolio_id=portfolio_id,
    )


@tool(needs_approval=True)
async def initialize_portfolio(
    context: RunContextWrapper[AgentContext],
    portfolio_id: str,
    cash: str | None = None,
    positions: list[OpeningPositionInput] | None = None,
    effective_at: str | None = None,
) -> dict[str, Any]:
    """Initialize one empty Portfolio once; returns operation, entry, and resulting-state details.

    Args:
        portfolio_id: Durable Portfolio identifier.
        cash: Opening cash in the Portfolio base currency as an exact decimal string, or null to omit cash.
        positions: Opening positions with exact decimal strings, or null to omit positions.
        effective_at: Optional timezone-aware ISO-8601 economic timestamp; null is only for current initialization.

    Returns:
        Operation identifier, appended entry summaries, and the resulting Portfolio state.
    """
    return await portfolio.initialize_portfolio(
        context.context.portfolios,
        portfolio_id=portfolio_id,
        cash=cash,
        positions=positions,
        effective_at=effective_at,
        source="agent",
    )


@tool(needs_approval=True)
async def record_portfolio_trade(
    context: RunContextWrapper[AgentContext],
    portfolio_id: str,
    code: str,
    market: str,
    side: Literal["BUY", "SELL"],
    quantity: str,
    price: str,
    commission: str,
    tax: str,
    other_fee: str,
    effective_at: str | None = None,
) -> dict[str, Any]:
    """Record a realized trade, not a Broker order; returns operation, entry, and resulting-state details.

    Args:
        portfolio_id: Durable Portfolio identifier.
        code: Instrument code.
        market: Instrument market identifier.
        side: Realized trade side, BUY or SELL.
        quantity: Positive traded quantity as an exact decimal string.
        price: Positive unit price in the Portfolio base currency as an exact decimal string.
        commission: Explicitly grounded non-negative commission as an exact decimal string; pass "0" for none.
        tax: Explicitly grounded non-negative tax as an exact decimal string; pass "0" for none.
        other_fee: Explicitly grounded non-negative other fee as an exact decimal string; pass "0" for none.
        effective_at: Optional timezone-aware ISO-8601 economic timestamp; null is only for a current event.

    Returns:
        Operation identifier, appended entry summaries, and the resulting Portfolio state.
    """
    return await portfolio.record_portfolio_trade(
        context.context.portfolios,
        portfolio_id=portfolio_id,
        code=code,
        market=market,
        side=side,
        quantity=quantity,
        price=price,
        commission=commission,
        tax=tax,
        other_fee=other_fee,
        effective_at=effective_at,
        source="agent",
    )


@tool(needs_approval=True)
async def record_portfolio_cash_flow(
    context: RunContextWrapper[AgentContext],
    portfolio_id: str,
    amount: str,
    effective_at: str | None = None,
) -> dict[str, Any]:
    """Record external capital, not investment income; returns operation, entry, and resulting-state details.

    A positive amount enters the Portfolio and a negative amount leaves it.

    Args:
        portfolio_id: Durable Portfolio identifier.
        amount: Signed amount in the Portfolio base currency as an exact decimal string.
        effective_at: Optional timezone-aware ISO-8601 economic timestamp; null is only for a current cash flow.

    Returns:
        Operation identifier, appended entry summaries, and the resulting Portfolio state.
    """
    return await portfolio.record_portfolio_cash_flow(
        context.context.portfolios,
        portfolio_id=portfolio_id,
        amount=amount,
        effective_at=effective_at,
        source="agent",
    )


@tool(needs_approval=True)
async def record_portfolio_income(
    context: RunContextWrapper[AgentContext],
    portfolio_id: str,
    gross_amount: str,
    tax: str,
    other_fee: str,
    code: str | None = None,
    market: str | None = None,
    effective_at: str | None = None,
) -> dict[str, Any]:
    """Record investment-generated cash, not external capital; returns operation, entry, and state details.

    Income may optionally be attributed to one instrument.

    Args:
        portfolio_id: Durable Portfolio identifier.
        gross_amount: Non-negative gross income in the base currency as an exact decimal string.
        tax: Explicitly grounded non-negative tax as an exact decimal string; pass "0" for none.
        other_fee: Explicitly grounded non-negative other fee as an exact decimal string; pass "0" for none.
        code: Optional instrument code; supply together with market.
        market: Optional instrument market identifier; supply together with code.
        effective_at: Optional timezone-aware ISO-8601 economic timestamp; null is only for current income.

    Returns:
        Operation identifier, appended entry summaries, and the resulting Portfolio state.
    """
    return await portfolio.record_portfolio_income(
        context.context.portfolios,
        portfolio_id=portfolio_id,
        gross_amount=gross_amount,
        tax=tax,
        other_fee=other_fee,
        code=code,
        market=market,
        effective_at=effective_at,
        source="agent",
    )


@tool(needs_approval=True)
async def adjust_portfolio_position(
    context: RunContextWrapper[AgentContext],
    portfolio_id: str,
    code: str,
    market: str,
    resulting_quantity: str,
    resulting_total_cost: str | None,
    reason: str,
    effective_at: str | None = None,
) -> dict[str, Any]:
    """Assert newly recognized position state; returns operation, entry, and resulting-state details.

    Do not use adjustment to erase a historically wrong Ledger entry; use correction instead.

    Args:
        portfolio_id: Durable Portfolio identifier.
        code: Instrument code.
        market: Instrument market identifier.
        resulting_quantity: Asserted non-negative quantity as an exact decimal string.
        resulting_total_cost: Asserted non-negative total cost as an exact decimal string, or null if unknown.
        reason: Human-readable reason for the state assertion.
        effective_at: Optional timezone-aware ISO-8601 economic timestamp; null is only for a current state assertion.

    Returns:
        Operation identifier, appended entry summaries, and the resulting Portfolio state.
    """
    return await portfolio.adjust_portfolio_position(
        context.context.portfolios,
        portfolio_id=portfolio_id,
        code=code,
        market=market,
        resulting_quantity=resulting_quantity,
        resulting_total_cost=resulting_total_cost,
        reason=reason,
        effective_at=effective_at,
        source="agent",
    )


@tool(needs_approval=True)
async def adjust_portfolio_cash(
    context: RunContextWrapper[AgentContext],
    portfolio_id: str,
    resulting_amount: str,
    reason: str,
    effective_at: str | None = None,
) -> dict[str, Any]:
    """Assert newly recognized cash state; returns operation, entry, and resulting-state details.

    The amount uses the Portfolio base currency. Use correction, not adjustment, for a wrong historical entry.

    Args:
        portfolio_id: Durable Portfolio identifier.
        resulting_amount: Asserted cash amount as an exact decimal string.
        reason: Human-readable reason for the state assertion.
        effective_at: Optional timezone-aware ISO-8601 economic timestamp; null is only for a current state assertion.

    Returns:
        Operation identifier, appended entry summaries, and the resulting Portfolio state.
    """
    return await portfolio.adjust_portfolio_cash(
        context.context.portfolios,
        portfolio_id=portfolio_id,
        resulting_amount=resulting_amount,
        reason=reason,
        effective_at=effective_at,
        source="agent",
    )


@tool(needs_approval=True)
async def correct_portfolio_entry(
    context: RunContextWrapper[AgentContext],
    portfolio_id: str,
    target_entry_id: str,
    reason: str,
    replacement: CorrectionReplacement,
    effective_at: str | None = None,
) -> dict[str, Any]:
    """Append a VOID and replacement for a wrong entry; returns operation, entries, and resulting state.

    Args:
        portfolio_id: Durable Portfolio identifier.
        target_entry_id: Ledger entry to void and replace; TRANSFER entries are not supported.
        reason: Human-readable reason for correcting the historical fact.
        replacement: Strictly typed ordinary Ledger payload to append after the VOID entry.
        effective_at: Optional timezone-aware ISO-8601 timestamp for the replacement; null preserves the target time.

    Returns:
        Operation identifier, VOID and replacement entry summaries, and the resulting Portfolio state.
    """
    return await portfolio.correct_portfolio_entry(
        context.context.portfolios,
        portfolio_id=portfolio_id,
        target_entry_id=target_entry_id,
        reason=reason,
        replacement=replacement,
        effective_at=effective_at,
        source="agent",
    )


@tool(needs_approval=True)
async def transfer_portfolio_position(
    context: RunContextWrapper[AgentContext],
    source_portfolio_id: str,
    destination_portfolio_id: str,
    code: str,
    market: str,
    quantity: str,
    transferred_cost: str | None,
    effective_at: str | None = None,
) -> dict[str, Any]:
    """Atomically transfer a position without inferring cost; returns paired entries and both states.

    Args:
        source_portfolio_id: Durable identifier of the Portfolio giving the position.
        destination_portfolio_id: Durable identifier of the Portfolio receiving the position.
        code: Instrument code.
        market: Instrument market identifier.
        quantity: Positive transferred quantity as an exact decimal string.
        transferred_cost: Non-negative transferred total cost as an exact decimal string, or null if unknown.
        effective_at: Optional timezone-aware ISO-8601 economic timestamp; null is only for a current transfer.

    Returns:
        One operation identifier, paired transfer entry summaries, and both resulting Portfolio states.
    """
    return await portfolio.transfer_portfolio_position(
        context.context.portfolios,
        source_portfolio_id=source_portfolio_id,
        destination_portfolio_id=destination_portfolio_id,
        code=code,
        market=market,
        quantity=quantity,
        transferred_cost=transferred_cost,
        effective_at=effective_at,
        source="agent",
    )


@tool(needs_approval=True)
async def transfer_portfolio_cash(
    context: RunContextWrapper[AgentContext],
    source_portfolio_id: str,
    destination_portfolio_id: str,
    amount: str,
    effective_at: str | None = None,
) -> dict[str, Any]:
    """Atomically transfer same-currency cash without FX; returns paired entries and both states.

    Args:
        source_portfolio_id: Durable identifier of the Portfolio giving cash.
        destination_portfolio_id: Durable identifier of the Portfolio receiving cash.
        amount: Positive transfer amount in the shared base currency as an exact decimal string.
        effective_at: Optional timezone-aware ISO-8601 economic timestamp; null is only for a current transfer.

    Returns:
        One operation identifier, paired transfer entry summaries, and both resulting Portfolio states.
    """
    return await portfolio.transfer_portfolio_cash(
        context.context.portfolios,
        source_portfolio_id=source_portfolio_id,
        destination_portfolio_id=destination_portfolio_id,
        amount=amount,
        effective_at=effective_at,
        source="agent",
    )
