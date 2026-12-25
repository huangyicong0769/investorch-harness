"""Run investment tools through the SDK, manual approvals, SQLite sessions and notifications."""

from __future__ import annotations

import ast
import json

import pytest
from agents import ModelSettings
from agents.testing import ScriptedModel, assistant_message, function_call

from investorch_harness.agents import create_agent
from investorch_harness.application import ApplicationCallbacks, PortfolioOperations, open_application_host
from investorch_harness.output import ToolOutput
from tests.support.config import make_test_config
from tests.support.model_connections import install_host_models
from tests.support.runtime import run_options

READS = {"list_portfolios", "get_portfolio", "get_portfolio_ledger"}
WRITES = {
    "create_portfolio",
    "update_portfolio",
    "archive_portfolio",
    "restore_portfolio",
    "initialize_portfolio",
    "record_portfolio_trade",
    "record_portfolio_cash_flow",
    "record_portfolio_income",
    "adjust_portfolio_position",
    "adjust_portfolio_cash",
    "correct_portfolio_entry",
    "transfer_portfolio_position",
    "transfer_portfolio_cash",
}


@pytest.mark.parametrize("overlay", [True, False])
def test_agent_exposes_read_only_inspection_and_approval_gated_writes(tmp_path, overlay):
    config = make_test_config(tmp_path, {"backtest": {"use_cnequity": overlay}})
    tools = {tool.name: tool for tool in create_agent(ScriptedModel(), ModelSettings(), config).tools}
    assert {name for name in tools if "portfolio" in name} == READS | WRITES
    assert all(tools[name].strict_json_schema for name in READS | WRITES | {"run_backtest"})
    assert all(tools[name].needs_approval is True for name in WRITES | {"run_backtest"})
    assert all(tools[name].needs_approval is False for name in READS)
    assert ("inspect_rqalpha_data" in tools) is not overlay
    if not overlay:
        assert tools["inspect_rqalpha_data"].needs_approval is False
    transfer = tools["transfer_portfolio_position"].params_json_schema
    assert transfer["additionalProperties"] is False
    assert set(transfer["properties"]) == {
        "source_portfolio_id",
        "destination_portfolio_id",
        "code",
        "market",
        "quantity",
        "effective_at",
    }
    correction = tools["correct_portfolio_entry"]
    schema = correction.params_json_schema
    assert schema["additionalProperties"] is False
    assert {typ["properties"]["type"]["const"] for typ in schema["$defs"].values()} == {
        "opening_cash",
        "opening_position",
        "trade",
        "cash_flow",
        "income",
        "position_adjustment",
        "cash_adjustment",
    }
    assert all(typ["additionalProperties"] is False for typ in schema["$defs"].values())


async def test_approval_transfer_and_failed_notification_preserve_one_ledger_operation(tmp_path, monkeypatch):
    config = make_test_config(tmp_path, {"compaction": {"auto_enabled": False}})
    reader = PortfolioOperations(config=config)
    initial = await reader.create(name="First", base_currency="CNY")
    target = await reader.create(name="Second", base_currency="CNY")
    model = ScriptedModel(
        (
            (
                function_call(
                    "record_portfolio_cash_flow", {"portfolio_id": initial.id, "amount": "100.0300"}, call_id="cash"
                ),
            ),
            (
                function_call(
                    "transfer_portfolio_cash",
                    {"source_portfolio_id": initial.id, "destination_portfolio_id": target.id, "amount": "40.01"},
                    call_id="transfer",
                ),
            ),
            (function_call("record_portfolio_cash_flow", {"portfolio_id": target.id, "amount": "25"}, call_id="deny"),),
            (function_call("get_portfolio", {"portfolio_id": target.id}, call_id="check"),),
            (assistant_message("Recorded and verified."),),
        )
    )
    install_host_models(
        monkeypatch, lambda _config, role: (model if role == "main" else ScriptedModel(), ModelSettings())
    )
    approvals, events, results = [], [], []

    async def approve(request, _reason):
        approvals.append(request.tool_name)
        return len(approvals) <= 2

    async def notify(event):
        events.append((event.portfolio_ids, event.mutated))
        if event.mutated:
            raise RuntimeError("Simulate a disconnected subscriber")

    async def capture(output, _seq):
        if isinstance(output.event, ToolOutput):
            results.append(output.event.output)

    async with open_application_host(
        config,
        manual_approval_handler=approve,
        callbacks=ApplicationCallbacks(handle_output=capture, handle_portfolio_tool_succeeded=notify),
        create_initial_session=False,
        enable_activity=False,
    ) as host:
        session = await host.sessions.create()
        await host.sessions.set_title(session, "Investment operation")
        await host.runtime.start_run(session, "Record a cash movement then transfer part of it.", run_options()).task
        model.assert_complete()
        assert approvals == ["record_portfolio_cash_flow", "transfer_portfolio_cash", "record_portfolio_cash_flow"]
        assert events == [((initial.id,), True), ((initial.id, target.id), True), ((target.id,), False)]
        assert await host.sessions.get_related_portfolio_ids(session) == (initial.id, target.id)
        first, second = await reader.list_ledger(initial.id), await reader.list_ledger(target.id)
        assert len(first) == 2 and len(second) == 1
        assert first[1].operation_id == second[0].operation_id == ast.literal_eval(results[1])["operation_id"]
        assert first[0].operation_id == ast.literal_eval(results[0])["operation_id"]
        assert all(entry.source == "agent" and entry.external_ref is None for entry in [*first, *second])
        assert ast.literal_eval(results[-1])["portfolio"]["portfolio_id"] == target.id
        replacement = await host.sessions.clear(session)
        await host.sessions.delete(replacement)
        assert await reader.list_ledger(initial.id) == first
        assert await reader.list_ledger(target.id) == second


@pytest.mark.parametrize("outcome", ["approved", "denied", "failed"])
async def test_inspection_and_backtest_respect_approval_and_forward_the_result(tmp_path, monkeypatch, outcome):
    """Exercise the real Agent loop with a controlled backtest service at the host boundary."""
    from investorch.api import BacktestDataError

    from investorch_harness.tools import quant

    config = make_test_config(tmp_path, {"compaction": {"auto_enabled": False}, "backtest": {"use_cnequity": False}})
    symbols = ["600000.XSHG"]
    arguments = {
        "strategy_path": "study.py",
        "start_date": "2025-01-06",
        "end_date": "2025-01-10",
        "initial_cash": 100000,
        "benchmark": "000001.XSHG",
        "parameters": {"stock_t1": False, "tax_multiplier": 0},
    }
    inspection = {"symbols": [{"order_book_id": symbols[0], "exists": True}]}
    artifacts = {"run_id": "example", "result_dir": "research/example"}
    receipt = {
        "run_id": "example",
        "runtime": {"stock_min_commission": 5},
        "engine_runtime": {"stock_cost": {"min_commission": 17}},
        "summary": {"cash": 123.45},
        "artifacts": artifacts,
    }
    calls = []
    results = []

    class Backtests:
        def __init__(self, *, config):
            self.root = config.root

        def inspect(self, requested):
            calls.append(("inspect", self.root, requested))
            return inspection

        def run(self, **request):
            overrides = request.pop("parameters")
            request["parameters"] = overrides.model_dump(exclude_none=True)
            calls.append(("run", self.root, request))
            if outcome == "failed":
                error = BacktestDataError(f"Unavailable data for {config.secret_values()[0]}")
                error.add_note("Backtest artifacts: " + json.dumps(artifacts))
                raise error
            return receipt

    monkeypatch.setattr(quant, "BacktestOperations", Backtests)
    model = ScriptedModel(
        (
            (function_call("inspect_rqalpha_data", {"symbols": symbols}, call_id="inspect"),),
            (function_call("run_backtest", arguments, call_id="simulate"),),
            (assistant_message("Checked."),),
        )
    )
    install_host_models(
        monkeypatch, lambda _config, role: (model if role == "main" else ScriptedModel(), ModelSettings())
    )

    async def approve(request, _reason):
        calls.append(("approval", request.tool_name))
        return outcome != "denied"

    async def capture(output, _seq):
        if isinstance(output.event, ToolOutput):
            results.append(output.event.output)

    async with open_application_host(
        config,
        manual_approval_handler=approve,
        callbacks=ApplicationCallbacks(handle_output=capture),
        create_initial_session=False,
        enable_activity=False,
    ) as host:
        session = await host.sessions.create()
        await host.sessions.set_title(session, "Test study")
        await host.runtime.start_run(session, "Inspect coverage and try the strategy.", run_options()).task
        model.assert_complete()
    expected = [("inspect", config.root, symbols), ("approval", "run_backtest")]
    if outcome != "denied":
        expected.append(("run", config.root, arguments))
    assert calls == expected
    assert len(results) == 2 and ast.literal_eval(results[0]) == inspection
    assert all(config.secret_values()[0] not in text for text in results)
    if outcome == "approved":
        assert ast.literal_eval(results[1]) == receipt
    elif outcome == "failed":
        assert "Unavailable data for <redacted>" in results[1]
        assert json.loads(results[1].split("Backtest artifacts: ")[1]) == artifacts


async def test_approved_position_transfer_uses_the_core_basis_and_preserves_its_snapshot(tmp_path, monkeypatch):
    from decimal import Decimal

    from investorch.api import InstrumentId, OpeningPosition

    config = make_test_config(tmp_path, {"compaction": {"auto_enabled": False}})
    ops = PortfolioOperations(config=config)
    source = await ops.create(name="Source", base_currency="CNY")
    target = await ops.create(name="Target", base_currency="CNY")
    stock = InstrumentId("600000", "SH")
    opening = await ops.initialize(
        source.id,
        positions=[OpeningPosition(stock, Decimal(600), Decimal(6002))],
        source="fixture",
    )
    arguments = {
        "source_portfolio_id": source.id,
        "destination_portfolio_id": target.id,
        "code": stock.code,
        "market": stock.market,
        "quantity": "300",
        "effective_at": None,
    }
    model = ScriptedModel(
        (
            (function_call("transfer_portfolio_position", arguments, call_id="move"),),
            (assistant_message("Recorded."),),
        )
    )
    install_host_models(
        monkeypatch, lambda _config, role: (model if role == "main" else ScriptedModel(), ModelSettings())
    )
    approvals = []

    async def approve(request, _reason):
        approvals.append(request.tool_name)
        return True

    async with open_application_host(
        config,
        manual_approval_handler=approve,
        create_initial_session=False,
        enable_activity=False,
    ) as host:
        session = await host.sessions.create()
        await host.sessions.set_title(session, "Paired transfer")
        await host.runtime.start_run(session, "Transfer 300 shares now.", run_options()).task
        model.assert_complete()
        assert approvals == ["transfer_portfolio_position"]
        assert await host.sessions.get_related_portfolio_ids(session) == (source.id, target.id)
    _, debit = await ops.list_ledger(source.id)
    (credit,) = await ops.list_ledger(target.id)
    assert debit.operation_id == credit.operation_id and debit.source == credit.source == "agent"
    assert debit.payload.transferred_cost == credit.payload.transferred_cost == 3001
    assert credit.payload.snapshot.components() == {opening.entries[0].entry_id: (300, 3001)}
    for portfolio in (source, target):
        assert (await ops.get_state(portfolio.id)).holdings[stock].total_cost == 3001
