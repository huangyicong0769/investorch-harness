"""Tests exercise the real SDK against controlled models. Never export test traces."""

import pytest
from agents import set_tracing_disabled
from investorch.api import Client

set_tracing_disabled(True)


@pytest.fixture(autouse=True)
def stop_disposable_services(tmp_path):
    """Production hosts leave Core running. Dispose only services inside this test's tree."""
    yield
    for config in tmp_path.rglob("core.toml"):
        if config.parent.resolve().is_relative_to(tmp_path.resolve()):
            service = Client(root=config.parent.resolve()).service
            if service.status()["state"] == "running":
                service.stop(force=True)
