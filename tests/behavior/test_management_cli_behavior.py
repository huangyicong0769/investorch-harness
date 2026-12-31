import json
import os
import subprocess
import sys

import pytest

from investorch_harness.config import load_config
from investorch_harness.initializer import initialize


def run_cli(tmp_path, *arguments):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return subprocess.run(
        [sys.executable, "-m", "investorch_harness", *arguments],
        env={**os.environ, "HOME": str(home)},
        capture_output=True,
        text=True,
        timeout=30,
    )


@pytest.mark.parametrize("command", [("doctor",), ("upgrade", "check")])
def test_management_checks_new_root_without_creating_it(tmp_path, command):
    root = tmp_path / "not-initialized"
    result = run_cli(tmp_path, *command, "--root", str(root), "--json")
    assert result.returncode == 1, result.stderr
    report = json.loads(result.stdout)
    assert report["scope"] == "full" and report["exit_code"] == 1
    assert any(item["code"] == "config" and item["status"] == "warning" for item in report["checks"])
    assert not root.exists()


def test_doctor_invalid_configuration_reports_error_without_secret_values(tmp_path):
    root = tmp_path / "invalid"
    root.mkdir()
    config = root / "investorch.toml"
    original = b'[secrets]\nkey = "secret-sentinel"\n[permission]\nmode = "invalid"\n'
    config.write_bytes(original)
    result = run_cli(tmp_path, "doctor", "--root", str(root), "--json")
    assert result.returncode == 2
    assert json.loads(result.stdout)["exit_code"] == 2
    assert "secret-sentinel" not in result.stdout + result.stderr
    assert config.read_bytes() == original
    assert sorted(path.name for path in root.iterdir()) == ["investorch.toml"]


def test_backup_cli_creates_and_verifies_without_touching_default_home(tmp_path):
    root = tmp_path / "source"
    from investorch.api import Client

    initialize(load_config(root))
    output = tmp_path / "backup.zip"
    client = Client(root=root)
    client.settings.snapshot()
    blocked = run_cli(tmp_path, "backup", "create", "--root", str(root), "--output", str(output))
    assert blocked.returncode != 0 and "Traceback" not in blocked.stderr
    # The unconditional offline warning also says "stop". Check the failure itself.
    reason = next((line for line in blocked.stderr.casefold().splitlines() if line.startswith("backup failed:")), "")
    assert "instance" in reason and "in use" in reason and "stop " in reason, blocked.stderr
    assert not output.exists() and client.service.status()["state"] == "running"
    client.service.stop()
    created = run_cli(tmp_path, "backup", "create", "--root", str(root), "--output", str(output))
    assert created.returncode == 0, created.stderr
    assert client.service.status()["state"] == "stopped"
    assert json.loads(created.stdout)["path"] == str(output)
    verified = run_cli(tmp_path, "backup", "verify", str(output))
    assert verified.returncode == 0, verified.stderr
    assert json.loads(verified.stdout)["verified"] is True
    assert json.loads(verified.stdout)["manifest"]["scope"] == "full"
    destination = tmp_path / "restored"
    restored = run_cli(tmp_path, "backup", "restore", str(output), "--destination", str(destination))
    assert restored.returncode == 0, restored.stderr
    assert json.loads(restored.stdout)["restored"] is True
    assert load_config(destination).sessions_db.is_file()
    assert load_config(destination).portfolio_db.is_file()
    refused = run_cli(tmp_path, "backup", "restore", str(output), "--destination", str(destination))
    assert refused.returncode != 0
    assert not (tmp_path / "home/.investorch").exists()


def test_plain_incomplete_existing_configuration_points_to_web_setup(tmp_path):
    home = tmp_path / "home"
    root = home / ".investorch"
    initialize(load_config(root))
    result = run_cli(tmp_path, "--plain")
    assert result.returncode == 0, result.stderr
    assert "investorch-agent web" in result.stdout


def test_command_reports_both_versions_without_binding_a_root(tmp_path, monkeypatch, capsys):
    from investorch_harness import cli

    monkeypatch.setenv("HOME", str(tmp_path))
    versions = {"investorch-harness": "7.8.9", "investorch": "5.6.7+custom"}
    monkeypatch.setattr(cli, "version", versions.__getitem__)
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == "investorch-harness 7.8.9 (investorch 5.6.7+custom)"
    assert not (tmp_path / ".investorch").exists()


@pytest.mark.parametrize("client", [(), ("--plain",)])
def test_terminal_binding_and_updates_share_an_explicit_core_root(tmp_path, client):
    import shlex

    from investorch.api import init_core

    root = tmp_path / "private copy"
    core = init_core(root=root, workspace="research/strategies", state="book/ledger")
    option = ["--root", str(root)]
    original = core.portfolio_db.read_bytes()
    refused = run_cli(tmp_path, "--update", *option)
    assert refused.returncode != 0
    assert f"investorch-agent web --root {shlex.quote(str(root))}" in refused.stderr
    assert not (core.state_dir / "harness.json").exists()

    started = run_cli(tmp_path, *client, *option)
    assert started.returncode == 0, started.stderr
    assert f"investorch-agent web --root {shlex.quote(str(root))}" in started.stdout
    assert (core.state_dir / "harness.json").exists()
    assert (core.state_dir / "sessions.db").exists()
    assert (core.workspace_dir / "skills/investorch-portfolio/SKILL.md").exists()
    updated = run_cli(tmp_path, "--update", *option)
    assert updated.returncode == 0 and "unchanged=6" in updated.stdout
    assert core.portfolio_db.read_bytes() == original
    assert not (root / "state").exists() and not (root / "workspace").exists()
    assert not (tmp_path / "home/.investorch").exists()


@pytest.mark.parametrize(
    "arguments",
    [
        ["--root", "relative", "--update"],
        ["--root", "", "--plain"],
        ["--root", "{first}", "web", "--root={second}"],
        ["--update", "--root", "{first}", "--root", "{second}"],
        ["migrate", "--root", "{first}", "sessions", "--root={second}", "--dry-run"],
        ["migrate", "sessions", "--database", "{first}", "--database={second}", "--dry-run"],
        ["doctor", "--root", "{first}", "--root={second}"],
        ["--plain", "--update"],
        ["--update", "web"],
        ["--up"],
        ["backup", "create", "--root", "{first}", "--root", "{second}", "--output", "{first}.zip"],
    ],
)
def test_ambiguous_invocations_do_not_start_a_client_or_write(tmp_path, arguments):
    first, second = tmp_path / "first", tmp_path / "second"
    result = run_cli(tmp_path, *(arg.format(first=first, second=second) for arg in arguments))
    assert result.returncode == 2 and "Traceback" not in result.stderr
    assert not first.exists() and not second.exists() and not first.with_suffix(".zip").exists()
    assert not (tmp_path / "home/.investorch").exists()


def test_root_at_either_end_selects_the_same_instance(tmp_path):
    root = tmp_path / "some copy"
    root.mkdir()
    config = root / "investorch.toml"
    config.write_text('[permission]\nmode = "invalid"\n')
    leading = run_cli(tmp_path, "--root", str(root), "doctor", "--json")
    trailing = run_cli(tmp_path, "doctor", "--root", str(root), "--json")
    for result in (leading, trailing):
        assert result.returncode == 2
        checks = json.loads(result.stdout)["checks"]
        assert any(c["code"] == "config" and c["status"] == "error" for c in checks)
    assert list(root.iterdir()) == [config]
    assert not (tmp_path / "home/.investorch").exists()


@pytest.mark.parametrize("target", ["instance", "portfolio"])
def test_core_migrations_offer_help_only(tmp_path, target):
    root = tmp_path / "private copy"
    result = run_cli(tmp_path, "--root", str(root), "migrate", target, "--dry-run")
    assert result.returncode == 2
    assert f"investorch migrate {target} --help" in result.stderr and "--dry-run" in result.stderr
    assert not root.exists() and not (tmp_path / "home/.investorch").exists()


def test_help_describes_the_available_clients_and_full_instance_without_setup(tmp_path):
    for args in (["--help"], ["web", "--help"], ["migrate", "sessions", "--help"], ["backup", "create", "--help"]):
        result = run_cli(tmp_path, *args)
        assert result.returncode == 0 and "investorch-agent" in result.stdout and "--root" in result.stdout
    assert not (tmp_path / "home/.investorch").exists()
