"""Run investment tools through the SDK, manual approvals, SQLite sessions and notifications."""

from __future__ import annotations

import ast
import asyncio
import json
import socket
import subprocess
import sys
import sysconfig
from contextlib import asynccontextmanager
from copy import deepcopy
from pathlib import Path
from unittest.mock import ANY, patch

import pytest
from agents import ModelSettings
from agents.testing import ScriptedModel, assistant_message, function_call
from agents.tool_context import ToolContext
from investorch.api import AsyncBacktests, AsyncClient

from investorch_harness.agents import create_agent
from investorch_harness.application import ApplicationCallbacks, open_application_host
from investorch_harness.context import AgentContext, ExecutionState
from investorch_harness.output import ToolOutput
from investorch_harness.tools import get_core_status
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
    assert all(
        tools[name].strict_json_schema
        for name in READS | WRITES | {"run_backtest", "get_backtest", "cancel_backtest", "get_core_status"}
    )
    assert all(tools[name].needs_approval is True for name in WRITES | {"run_backtest", "cancel_backtest"})
    assert all(tools[name].needs_approval is False for name in READS | {"get_backtest", "get_core_status"})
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
    reader = AsyncClient(root=config.root).portfolios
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
    config.update("backtest.default_initial_cash", 4321, persist=False)
    symbols = ["600000.XSHG"]
    arguments = {
        "strategy_path": "study.py",
        "start_date": "2025-01-06",
        "end_date": "2025-01-10",
        "initial_cash": 100000,
        "benchmark": "000001.XSHG",
        "parameters": {"stock_t1": False, "tax_multiplier": 0, "volume_limit": None},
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
        def __init__(self, *, root):
            self.root = root
            self.backtests = self

        async def inspect(self, requested):
            calls.append(("inspect", self.root, requested))
            return deepcopy(inspection)

        async def run(self, **request):
            overrides = request.pop("parameters")
            request["parameters"] = {name: getattr(overrides, name) for name in overrides.model_fields_set}
            calls.append(("run", self.root, request))
            if outcome == "failed":
                error = BacktestDataError(f"Unavailable data for {config.secret_values()[0]}")
                error.add_note("Backtest artifacts: " + json.dumps(artifacts))
                raise error
            return deepcopy(receipt)

    monkeypatch.setattr(quant, "AsyncClient", Backtests)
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
    assert len(results) == 2
    assert ast.literal_eval(results[0]) == inspection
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
    ops = AsyncClient(root=config.root).portfolios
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


@pytest.fixture
def gated_study(tmp_path):
    """Hold the selected Worker interpreter at startup until its test connection closes."""
    env = tmp_path / "worker"
    subprocess.run(["uv", "venv", "--offline", "--no-project", "--python", sys.executable, env], check=True, timeout=20)
    packages = Path(sysconfig.get_path("purelib", scheme="venv", vars={"base": str(env)}))
    python = env / "bin/python"
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        listener.setblocking(False)
        # Share the installed dependencies without touching the test runner's Python.
        (packages / "sitecustomize.py").write_text(
            "import site, socket\n"
            f"site.addsitedir({sysconfig.get_path('purelib')!r})\n"
            f"with socket.create_connection({listener.getsockname()!r}, timeout=15) as gate:\n"
            "    gate.recv(1)\n"
        )
        config = make_test_config(
            tmp_path, {"compaction": {"auto_enabled": False}, "backtest": {"python_executable": str(python)}}
        )
        (config.workspace_dir / "study.py").write_text("def init(context): pass\n")
        yield config, listener


@asynccontextmanager
async def _hold_worker(listener):
    connection, _ = await asyncio.wait_for(asyncio.get_running_loop().sock_accept(listener), timeout=15)
    with connection:
        yield


async def test_detached_study_survives_session_clear_and_client_exit(gated_study):
    """A detached run outlives the client and reaches its missing-bundle failure only after release."""
    config, listener = gated_study
    client = AsyncClient(root=config.root)
    assert (await client.service.status())["state"] == "stopped"
    child = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "tests.support.backtest_host",
        str(config.root),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(child.communicate(), timeout=60)
    finally:
        if child.returncode is None:
            child.kill()
            await asyncio.wait_for(child.wait(), timeout=10)
    assert child.returncode == 0, stderr.decode()
    receipt = json.loads(stdout)
    assert receipt["approvals"] == ["run_backtest"]
    assert receipt["status"] in {"QUEUED", "RUNNING"}
    run_id = receipt["run_id"]
    async with _hold_worker(listener):
        assert (await client.service.status())["service"]["pid"] == receipt["pid"]
        live = await client.backtests.status(run_id)
        assert live["run_id"] == run_id
        assert live["status"] == "RUNNING"
    result = await client.backtests.wait(run_id, timeout=60)
    assert result["status"] == "FAILED"
    assert result["worker"]["pid"] not in (child.pid, receipt["pid"])
    saved = await client.backtests.show(run_id)
    request = saved["request"]
    assert request["submitted"]["initial_cash"] == request["initial_cash"] == 4321
    # Of the two explicit nulls, only price_limit has a temporary value to inherit.
    assert request["submitted"]["parameters"] == {
        "tax_multiplier": 0,
        "stock_t1": False,
        "slippage": 0.002,
        "price_limit": False,
        "volume_limit": None,
    }
    assert request["runtime"]["tax_multiplier"] == 0
    assert request["runtime"]["slippage"] == 0.002
    assert request["runtime"]["price_limit"] is False
    assert saved["status"] == "FAILED"
    assert "RQAlpha bundle" in saved["error"]["message"]
    assert [run["run_id"] for run in (await client.backtests.list())["runs"]] == [run_id]


async def test_core_status_on_stopped_root_does_not_start_service(tmp_path):
    config = make_test_config(tmp_path)
    core = AsyncClient(root=config.root)
    before = await core.service.status()
    assert before["state"] == "stopped"
    # Invoke the tool directly so a host's own settings reads cannot start Core first.
    context = ToolContext(
        context=AgentContext(
            config, ExecutionState(), session_id="session", run_id="status", portfolios=core.portfolios
        ),
        tool_name=get_core_status.name,
        tool_call_id="status",
        tool_arguments="{}",
    )
    reply = await get_core_status.on_invoke_tool(context, "{}")
    assert await core.service.status() == before
    assert reply == before


async def test_task_tools_read_existing_failure_without_resubmission_and_gate_cancellation(tmp_path, monkeypatch):
    config = make_test_config(tmp_path, {"compaction": {"auto_enabled": False}})
    core = AsyncClient(root=config.root)
    await core.settings.update_many({"backtest.python_executable": str(config.root / "missing-python")})
    (config.workspace_dir / "study.py").write_text("def init(context): pass\n")
    receipt = await core.backtests.submit("study.py", "2025-01-02", "2025-01-15")
    run_id = receipt["run_id"]
    failure = await core.backtests.wait(run_id, timeout=15)
    assert failure["status"] == "FAILED"
    assert failure["error"]["message"]
    # A real cancellation of a terminal task is indistinguishable from status in its receipt.
    with patch.object(AsyncBacktests, "cancel", autospec=True, side_effect=AsyncBacktests.cancel) as cancel:
        waited = await _review_and_request_cancellation(config, monkeypatch, failure, approve=False)
        cancel.assert_not_awaited()
    assert ast.literal_eval(waited) == failure
    assert (await core.backtests.list())["runs"] == [failure]


@pytest.mark.parametrize(("approve", "expected"), [(False, "RUNNING"), (True, "CANCELLED")], ids=["deny", "approve"])
async def test_task_tools_time_out_on_active_study_and_only_cancel_with_approval(
    gated_study, monkeypatch, approve, expected
):
    config, listener = gated_study
    core = AsyncClient(root=config.root)
    await core.settings.update_many({"backtest.max_workers": 1})
    run_id = (await core.backtests.submit("study.py", "2025-01-02", "2025-01-15"))["run_id"]
    async with _hold_worker(listener):
        # The most recent run is a different study. Only the requested one is still running.
        newer = await core.backtests.submit("study.py", "2025-01-06", "2025-01-10")
        assert newer["status"] == "QUEUED"
        cancelled = await core.backtests.cancel(newer["run_id"])
        assert cancelled["status"] == "CANCELLED"
        live = await core.backtests.status(run_id)
        assert live["status"] == "RUNNING"
        waited = await _review_and_request_cancellation(config, monkeypatch, live, approve=approve)
        assert "WAIT_TIMEOUT" in waited and run_id in waited
        after = await core.backtests.status(run_id)
        assert after["status"] == expected
        runs = (await core.backtests.list())["runs"]
        assert len(runs) == 2 and after in runs and cancelled in runs


async def _review_and_request_cancellation(config, monkeypatch, study, *, approve):
    run_id = study["run_id"]
    core = AsyncClient(root=config.root)
    before = await core.service.status()
    assert before["state"] == "running"
    expected_listing = await core.backtests.list()
    assert study in expected_listing["runs"]
    timeout = 0.1
    model = ScriptedModel(
        (
            (function_call("get_core_status", {}, call_id="service"),),
            (function_call("get_backtest", {"action": "list"}, call_id="list"),),
            (function_call("get_backtest", {"action": "status", "run_id": run_id}, call_id="status"),),
            (function_call("get_backtest", {"action": "wait", "run_id": run_id, "timeout": timeout}, call_id="wait"),),
            (function_call("get_backtest", {"action": "show", "run_id": run_id}, call_id="show"),),
            (function_call("cancel_backtest", {"run_id": run_id}, call_id="cancel"),),
            (assistant_message("Checked."),),
        )
    )
    install_host_models(monkeypatch, lambda _, role: (model if role == "main" else ScriptedModel(), ModelSettings()))
    approvals, outputs = [], []

    async def decide(request, _reason):
        approvals.append((request.tool_name, json.loads(request.arguments)))
        return approve

    async def capture(output, _seq):
        if isinstance(output.event, ToolOutput):
            outputs.append(output.event.output)

    async with open_application_host(
        config,
        manual_approval_handler=decide,
        callbacks=ApplicationCallbacks(handle_output=capture),
        create_initial_session=False,
        enable_activity=False,
    ) as host:
        session = await host.sessions.create()
        await host.sessions.set_title(session, "Check saved study")
        with patch.object(AsyncBacktests, "wait", autospec=True, side_effect=AsyncBacktests.wait) as wait:
            run = host.runtime.start_run(session, "Check the study and request cancellation.", run_options())
            await asyncio.wait_for(run.task, timeout=10)
            wait.assert_awaited_once_with(ANY, run_id, timeout=timeout)
        model.assert_complete()
    assert approvals == [("cancel_backtest", {"run_id": run_id})]
    service, listing, status, waited, shown, *cancellation = outputs
    assert ast.literal_eval(service) == before
    assert (await core.service.status())["service"] == before["service"]
    assert ast.literal_eval(listing) == expected_listing
    assert ast.literal_eval(status) == study
    report = ast.literal_eval(shown)
    assert report["run_id"] == run_id and report["status"] == study["status"]
    assert report["error"] == study["error"]
    assert report["request"]["strategy_path"] == "study.py"
    if approve:
        result = ast.literal_eval(cancellation[0])
        assert result["run_id"] == run_id and result["status"] == "CANCELLED"
    return waited
