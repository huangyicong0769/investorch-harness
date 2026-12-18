"""Run investment tools through the SDK, manual approvals, SQLite sessions and notifications."""

from __future__ import annotations

import ast
import json
from decimal import Decimal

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
def test_investment_tools_keep_original_approval_and_replacement_contract(tmp_path, overlay):
    config = make_test_config(tmp_path, {"backtest": {"use_cnequity": overlay}})
    tools = {tool.name: tool for tool in create_agent(ScriptedModel(), ModelSettings(), config).tools}
    assert {name for name in tools if "portfolio" in name} == READS | WRITES
    assert all(tools[name].needs_approval is True for name in WRITES | {"run_backtest"})
    assert all(tools[name].needs_approval is False for name in READS)
    assert ("inspect_rqalpha_data" in tools) is not overlay
    if not overlay:
        assert tools["inspect_rqalpha_data"].needs_approval is False
    correction = tools["correct_portfolio_entry"]
    assert correction.strict_json_schema is True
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
        assert ast.literal_eval(results[-1])["state"]["cash"] == {"CNY": "40.01"}
        replacement = await host.sessions.clear(session)
        await host.sessions.delete(replacement)
        assert await reader.list_ledger(initial.id) == first
        assert await reader.list_ledger(target.id) == second
        assert (await reader.get_state(initial.id)).cash["CNY"] == Decimal("60.0200")


@pytest.mark.parametrize("approved", [True, False])
async def test_backtest_approval_and_missing_bundle_feedback(tmp_path, monkeypatch, approved):
    config = make_test_config(tmp_path, {"compaction": {"auto_enabled": False}})
    strategy = config.workspace_dir / "fixture.py"
    strategy.write_text("def init(context): pass\n")
    arguments = {
        "strategy_path": strategy.name,
        "start_date": "2025-01-06",
        "end_date": "2025-01-10",
        "initial_cash": 100000,
        "parameters": {"stock_t1": False, "tax_multiplier": 0},
    }
    model = ScriptedModel(
        (
            (function_call("run_backtest", arguments, call_id="simulate"),),
            (assistant_message("Checked."),),
        )
    )
    install_host_models(
        monkeypatch, lambda _config, role: (model if role == "main" else ScriptedModel(), ModelSettings())
    )
    approvals, results = [], []

    async def approve(request, _reason):
        approvals.append(request.tool_name)
        return approved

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
        await host.sessions.set_title(session, "Backtest")
        await host.runtime.start_run(session, "Try this test strategy.", run_options()).task
        model.assert_complete()
        assert approvals == ["run_backtest"]
        assert len(results) == 1 and config.secret_values()[0] not in results[0]
        if not approved:
            assert not config.backtest_artifact_dir.exists()
            return
        assert "Backtest artifacts: " in results[0], results
        artifacts = json.loads(results[0].split("Backtest artifacts: ")[1])
        run = config.backtest_artifact_dir / artifacts["run_id"]
        assert run == config.workspace_dir / artifacts["result_dir"]
        assert json.loads((run / "diagnostics.json").read_text())["status"] == "failed"
        assert (run / "strategy.py").read_bytes() == strategy.read_bytes()
        request = json.loads((run / "request.json").read_text())
        assert request["runtime"]["stock_t1"] is False
        assert request["runtime"]["tax_multiplier"] == 0


async def test_bundled_strategy_uses_approved_sdk_and_core_artifacts(tmp_path, monkeypatch):
    """Run the pinned Skills study against its generated offline teaching data."""
    import runpy

    from investorch.api import open_core

    from scripts.bundle_skills import ARCHIVE, LOCK, read_archive

    config = make_test_config(tmp_path, {"compaction": {"auto_enabled": False}})
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("MPLCONFIGDIR", str(tmp_path / "matplotlib"))
    _, files = read_archive(ARCHIVE, json.loads(LOCK.read_text())["sha256"])
    fixture = tmp_path / "synthetic_bundle.py"
    fixture.write_bytes(files["examples/synthetic_bundle.py"])
    teaching = runpy.run_path(str(fixture))
    teaching["write_bundle"](config.rqalpha_bundle_dir)
    strategy = config.workspace_dir / "momentum20.py"
    strategy.write_bytes((config.workspace_dir / "skills/rqalpha-strategy/assets/momentum20.py").read_bytes())
    symbols = [*teaching["STOCKS"], teaching["BENCHMARK"]]
    args = {
        "strategy_path": strategy.name,
        "start_date": teaching["START"],
        "end_date": teaching["END"],
        "initial_cash": teaching["CASH"],
        "benchmark": teaching["BENCHMARK"],
        "parameters": None,
    }
    model = ScriptedModel(
        (
            (function_call("inspect_rqalpha_data", {"symbols": symbols}, call_id="inspect"),),
            (function_call("run_backtest", args, call_id="execute"),),
            (assistant_message("Checked the synthetic study."),),
        )
    )
    install_host_models(
        monkeypatch, lambda _config, role: (model if role == "main" else ScriptedModel(), ModelSettings())
    )
    approvals, results = [], []

    async def approve(request, _reason):
        approvals.append(request.tool_name)
        return True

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
        await host.sessions.set_title(session, "Synthetic momentum study")
        await host.runtime.start_run(session, "Use the approved fixture and run one study.", run_options()).task
        model.assert_complete()
    assert approvals == ["run_backtest"]
    assert len(results) == 2 and not any(text.startswith("Error:") for text in results), results
    inspection, receipt = map(ast.literal_eval, results)
    assert {item["order_book_id"] for item in inspection["symbols"] if item["exists"]} == set(symbols)
    saved = open_core(root=config.root).backtests.show(receipt["run_id"])
    assert saved["diagnostics"]["status"] == "completed"
    assert saved["runtime"] == receipt["runtime"]
    assert saved["summary"] == receipt["summary"]
    assert (config.workspace_dir / saved["artifacts"]["strategy"]).read_bytes() == strategy.read_bytes()
    trades = config.workspace_dir / saved["artifacts"]["trades"]
    assert len(trades.read_text().splitlines()) > 1
