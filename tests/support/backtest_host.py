"""Submit one approved study in a short-lived Harness process on a disposable Root."""

import ast
import asyncio
import json
import sys
from pathlib import Path

from agents import ModelSettings, set_tracing_disabled
from agents.testing import ScriptedModel, assistant_message, function_call
from investorch.api import AsyncClient
from pytest import MonkeyPatch

from investorch_harness.application import ApplicationCallbacks, open_application_host
from investorch_harness.config import load_config
from investorch_harness.output import ToolOutput
from tests.support.model_connections import install_host_models
from tests.support.runtime import run_options


async def submit(root: Path) -> dict:
    set_tracing_disabled(True)
    config = load_config(root=root)
    config.update_many(
        {
            "backtest.default_initial_cash": 4321,
            "backtest.slippage": 0.002,
            "backtest.price_limit": False,
            "backtest.tax_multiplier": 0.2,
        },
        persist=False,
    )
    arguments = {
        "strategy_path": "study.py",
        "start_date": "2025-01-02",
        "end_date": "2025-01-15",
        "parameters": {"tax_multiplier": 0, "stock_t1": False, "price_limit": None, "volume_limit": None},
        "detach": True,
    }
    model = ScriptedModel(
        (
            (function_call("run_backtest", arguments, call_id="submit"),),
            (assistant_message("Submitted."),),
        )
    )
    approvals = []
    results = []

    async def approve(request, _reason):
        approvals.append(request.tool_name)
        return request.tool_name == "run_backtest"

    async def capture(output, _seq):
        if isinstance(output.event, ToolOutput):
            results.append(output.event.output)

    with MonkeyPatch.context() as patch:
        install_host_models(patch, lambda _, role: (model if role == "main" else ScriptedModel(), ModelSettings()))
        async with open_application_host(
            config,
            manual_approval_handler=approve,
            callbacks=ApplicationCallbacks(handle_output=capture),
            create_initial_session=False,
            enable_activity=False,
        ) as host:
            session = await host.sessions.create()
            await host.sessions.set_title(session, "Isolated study")
            await host.runtime.start_run(session, "Submit the approved detached study.", run_options()).task
            model.assert_complete()
            assert approvals == ["run_backtest"] and len(results) == 1
            receipt = ast.literal_eval(results[0])
            service = await AsyncClient(root=root).service.status()
            replacement = await host.sessions.clear(session)
            await host.sessions.delete(replacement)
            return {
                "pid": service["service"]["pid"],
                "run_id": receipt["run_id"],
                "status": receipt["status"],
                "approvals": approvals,
            }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(submit(Path(sys.argv[1])))))
