"""Guard the public package boundary and the original SDK tool contract."""

import ast
import hashlib
import importlib
import json
from pathlib import Path

import investorch_harness


def test_no_private_core_imports_ledger_writers_or_local_backtest_engine() -> None:
    root = Path(investorch_harness.__file__).parent
    allowed = {"investorch.api", "investorch.contracts", "investorch.contracts.portfolio"}
    for obsolete in ("portfolio", "backtest", "application/portfolios.py", "portfolio_presentation.py"):
        assert not (root / obsolete).exists()
    for file in root.rglob("*.py"):
        if "resources" in file.parts:
            continue  # The packaged, independently reviewed strategy examples import rqalpha.api.
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            modules = []
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
                if node.module == "investorch.contracts":
                    assert all(alias.name == "portfolio" for alias in node.names)
            for module in modules:
                assert module.split(".")[0] != "rqalpha", file
                assert module.split(".")[0] != "investorch" or module in allowed, (file, module)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "connect":
                assert "portfolio" not in ast.unparse(node), file
            if isinstance(node, ast.Name):
                assert node.id != "_run_backtest", file
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                normalized = " ".join(node.value.lower().split())
                assert not any(
                    word in normalized
                    for word in (
                        "insert into ledger_entries",
                        "insert into portfolios",
                        "update portfolios set",
                        "create table portfolios",
                        "create table if not exists portfolios",
                        "investorch.backtest.",
                    )
                ), file


def test_sdk_investment_contract_matches_033() -> None:
    # Canonical SDK export at 4cd79ca78b21941590625d10b3be793cdc2961ee.
    contract = {}
    for module in ("portfolio", "quant"):
        tools = importlib.import_module(f"investorch_harness.tools.{module}")
        for name, tool in vars(tools).items():
            if hasattr(tool, "params_json_schema") and getattr(tool, "name", None) == name:
                contract[name] = dict(
                    description=tool.description,
                    parameters=tool.params_json_schema,
                    strict=tool.strict_json_schema,
                    approval=tool.needs_approval,
                )
    assert len(contract) == 18
    payload = json.dumps(contract, sort_keys=True, ensure_ascii=False, indent=2) + "\n"
    assert (
        hashlib.sha256(payload.encode()).hexdigest()
        == "a8f3d54299f25a4261a942c09c87660295a1976ddeba16bd1f4f64f589a7a7de"
    )
