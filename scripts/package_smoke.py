from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from importlib.metadata import distribution
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

from investorch.api import Client

import investorch_harness
from investorch_harness.config import load_config
from investorch_harness.skills.validation import validate_skill
from investorch_harness.web.assets import STATIC_DIR

BUILTIN_SKILLS = (
    "investorch-configuration",
    "investorch-portfolio",
    "qmt-strategy",
    "rqalpha-strategy",
    "skill-creator",
    "skill-installer",
)


def _run(command: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=True, env=env, text=True, capture_output=True, timeout=60)


def request(origin: str, path: str, *, method: str = "GET", body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Origin": origin, **({"Content-Type": "application/json"} if data is not None else {})}
    message = Request(origin + path, data=data, headers=headers, method=method)
    with build_opener(ProxyHandler({})).open(message, timeout=30) as response:
        payload = response.read()
        return json.loads(payload) if "application/json" in response.headers.get("Content-Type", "") else payload


@contextmanager
def running_web(executable: str, home: Path, root: Path):
    """Run the installed production entrypoint under a disposable HOME."""
    with socket.socket() as socket_:
        socket_.bind(("127.0.0.1", 0))
        port = socket_.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryFile(mode="w+b") as log:
        process = subprocess.Popen(
            [executable, "web", "--root", str(root), "--port", str(port)],
            env={**os.environ, "HOME": str(home)},
            stdout=log,
            stderr=log,
        )
        try:
            deadline = time.monotonic() + 45
            while True:
                if process.poll() is not None:
                    log.seek(0)
                    raise AssertionError(f"Web exited before readiness: {log.read().decode(errors='replace')}")
                try:
                    request(origin, "/api/setup/state")
                    break
                except URLError:
                    if time.monotonic() >= deadline:
                        raise AssertionError("Web did not start within 45 seconds") from None
                    time.sleep(0.1)
            yield process, origin
        finally:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
                raise AssertionError("Web failed to shut down gracefully") from None


def complete_neutral_setup(origin: str) -> None:
    changes = {
        "secrets.PACKAGE_SMOKE_KEY": "not-a-real-provider-key",
        "models.primary": {
            "type": "openai_compatible",
            "base_url": "http://127.0.0.1:9/v1",
            "api_key_secret": "PACKAGE_SMOKE_KEY",
        },
    }
    for role in ("main", "activity", "permission", "compact"):
        changes.update(
            {
                f"agents.{role}.model": "primary",
                f"agents.{role}.name": "package-smoke-model",
                f"agents.{role}.context_window_tokens": 131072,
            }
        )
    request(origin, "/api/setup/config", method="PATCH", body={"changes": changes})
    assert request(origin, "/api/setup/complete", method="POST")["status"] == "ready"


def main() -> None:
    package_file = Path(investorch_harness.__file__ or "").resolve()
    package_distribution = distribution("investorch-harness")
    installed_package = Path(package_distribution.locate_file("investorch_harness")).resolve()
    assert package_file.parent == installed_package
    assert package_distribution.metadata["Name"] == "investorch-harness"
    assert package_distribution.metadata["Author"] == "InvestOrch contributors"
    license_text = package_distribution.read_text("licenses/LICENSE")
    expression = package_distribution.metadata["License-Expression"]
    assert license_text and f"SPDX-License-Identifier: {expression}" in license_text.splitlines()
    assert set(package_distribution.metadata.get_all("License-File") or []) == {
        "LICENSE",
        "NOTICE",
        "THIRD_PARTY_NOTICES.md",
    }
    project_urls = dict(value.split(", ", 1) for value in package_distribution.metadata.get_all("Project-URL") or [])
    assert project_urls == {
        "Documentation": "https://github.com/huangyicong0769/investorch-harness#readme",
        "Homepage": "https://github.com/huangyicong0769/investorch-harness",
        "Issues": "https://github.com/huangyicong0769/investorch-harness/issues",
        "Repository": "https://github.com/huangyicong0769/investorch-harness.git",
    }
    assert {
        entry.name: entry.value for entry in package_distribution.entry_points if entry.group == "console_scripts"
    } == {"investorch-agent": "investorch_harness.cli:entrypoint"}
    requires = package_distribution.requires or []
    assert not any(req.lower().startswith(("rqalpha", "cnequity")) or "@" in req for req in requires)
    for obsolete in ("portfolio", "backtest", "application/portfolios.py", "portfolio_presentation.py"):
        assert not (installed_package / obsolete).exists()
    assert not any(
        str(path).startswith(("investorch/", "vendor/", "wheelhouse/")) for path in package_distribution.files
    )
    assert not (Path.cwd() / "pyproject.toml").exists()
    assert not (Path.cwd() / "src").exists()

    resources = package_file.parent / "resources"
    assert not (resources / "investorch.toml").exists()
    assert (resources / "MEMORY.md.template").is_file()
    bundled_skills = resources / "skills"
    assert sorted(path.name for path in bundled_skills.iterdir() if path.is_dir()) == list(BUILTIN_SKILLS)
    for name in BUILTIN_SKILLS:
        skill = validate_skill(bundled_skills / name, source_type="builtin")
        assert skill.metadata.name == name

    assert (STATIC_DIR / "index.html").is_file()
    assert any(path.is_file() for path in (STATIC_DIR / "assets").iterdir())
    assert (STATIC_DIR / "THIRD_PARTY_LICENSES.txt").is_file()

    executable = shutil.which("investorch-agent")
    assert executable is not None
    help_text = _run([executable, "--help"]).stdout
    assert help_text == _run([sys.executable, "-m", "investorch_harness", "--help"]).stdout
    versions = _run([executable, "--version"]).stdout
    assert versions.startswith(f"investorch-harness {package_distribution.version} ")
    _run([executable, "web", "--help"])

    with tempfile.TemporaryDirectory(prefix="investorch-package-smoke-") as temp_dir:
        temp = Path(temp_dir)
        home = temp / "home"
        home.mkdir()
        root = temp / "private copy"
        core = Client(root=root)
        try:
            with running_web(executable, home, root) as (process, origin):
                pid = process.pid
                assert request(origin, "/api/setup/state")["status"] == "setup_required"
                assert b"<html" in request(origin, "/setup")
                schema = request(origin, "/api/config/schema")
                assert "properties" in schema
                config = load_config(root=root)
                assert config["runtime.max_turns"] == 100
                assert config["agents.main.name"] is None
                assert config.readiness()
                complete_neutral_setup(origin)
                assert request(origin, "/api/setup/state")["status"] == "ready"
                assert process.pid == pid and process.poll() is None
                service = core.service.status()
                assert service["state"] == "running" and service["service"]["pid"] != pid
                portfolio = core.portfolios.create(name="Smoke", base_currency="CNY")
                view = request(origin, f"/api/portfolios/{portfolio.id}")
                assert view["portfolio"]["name"] == "Smoke"
                created = request(origin, "/api/sessions", method="POST")
                assert created["session"]["session_id"]
                assert request(origin, "/api/setup/complete", method="POST")["status"] == "ready"
            assert core.service.status()["service"]["pid"] == service["service"]["pid"]
            assert core.portfolios.get(portfolio.id) == portfolio
        finally:
            if core.service.status()["state"] == "running":
                core.service.stop()
        assert (config.state_dir / "harness.json").is_file()
        assert config.sessions_db.is_file()
        update = _run([executable, "--update", "--root", str(root)], env={**os.environ, "HOME": str(home)})
        assert "unchanged=6" in update.stdout
        assert not (home / ".investorch").exists()
        assert (root / "investorch.toml").is_file()
        assert (root / "mcp.toml").is_file()

        workspace = config.workspace_dir
        assert (workspace / "MEMORY.md").read_bytes() == (resources / "MEMORY.md.template").read_bytes()
        assert not (workspace / "memory" / "configuration.md").exists()
        assert not (workspace / "memory" / "rqalpha.md").exists()
        registry_path = config.state_dir / "skills.json"
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        assert registry == {
            "schema_version": 1,
            "skills": {name: {"enabled": True, "source": {"type": "builtin"}} for name in BUILTIN_SKILLS},
        }
        for name in BUILTIN_SKILLS:
            installed = validate_skill(workspace / "skills" / name, source_type="builtin")
            bundled = validate_skill(bundled_skills / name, source_type="builtin")
            assert installed.metadata == bundled.metadata
            assert installed.files == bundled.files
            for relative_path in bundled.files:
                assert (workspace / "skills" / name / relative_path).read_bytes() == (
                    bundled_skills / name / relative_path
                ).read_bytes()
    print(
        json.dumps(
            {
                "package": "passed",
                "production_setup": "passed",
                "same_process_host": "passed",
                "shared_core_after_web_exit": "passed",
                "provider_requests": 0,
                "harness": package_distribution.version,
                "core": distribution("investorch").version,
                "bundled_skills": len(BUILTIN_SKILLS),
            }
        )
    )


if __name__ == "__main__":
    main()
