"""Verify settings composition and ownership with real TOML files and isolated Core instances."""

import tomllib
from pathlib import Path

import pytest
from investorch.api import Client, CoreConfig, init_core

from investorch_harness.config import ConfigError, load_config
from investorch_harness.initializer import initialize


def files(root: Path) -> dict[Path, bytes]:
    return {
        path.relative_to(root): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and path.suffix != ".log"
    }


def test_external_settings_refresh_the_next_snapshot_with_restart_and_temporary_values(tmp_path):
    config = load_config(tmp_path)
    initialize(config)
    original = config.snapshot()
    initial_host = config.root_config_path.read_bytes()
    core = Client(root=tmp_path)
    defaults = core.settings.snapshot()
    t1 = defaults["backtest.stock_t1"]
    overlay = defaults["backtest.use_cnequity"]
    config.update("backtest.stock_t1", not t1, persist=False)
    assert Client(root=tmp_path).settings.snapshot()["backtest.stock_t1"] is t1
    core.settings.update_many(
        {
            "backtest.default_initial_cash": 120000,
            "backtest.rqalpha_bundle_dir": "new/bundle",
            "backtest.use_cnequity": not overlay,
            "cnequity.config_path": "other/equity.toml",
            "portfolio_tools.default_ledger_limit": 53,
        }
    )
    with pytest.raises(ConfigError, match="changed"):
        config.update("backtest.default_initial_cash", 17)
    fresh = config.snapshot()
    assert set(fresh.pending_restart()) == {
        "backtest.rqalpha_bundle_dir",
        "backtest.use_cnequity",
        "cnequity.config_path",
    }
    assert fresh["backtest.default_initial_cash"] == 120000
    assert fresh["portfolio_tools.default_ledger_limit"] == 53
    assert fresh.rqalpha_bundle_dir == original.rqalpha_bundle_dir
    assert fresh.cnequity_config_path == original.cnequity_config_path
    assert fresh["backtest.use_cnequity"] is overlay
    assert fresh["backtest.stock_t1"] is not t1
    assert fresh.public(saved=True)["backtest"]["stock_t1"] is t1
    assert fresh.public(saved=True)["backtest"]["use_cnequity"] is not overlay
    assert original.snapshot()["backtest.default_initial_cash"] == defaults["backtest.default_initial_cash"]
    assert config.root_config_path.read_bytes() == initial_host
    assert load_config(tmp_path)["backtest.use_cnequity"] is not overlay
    config.update("runtime.max_turns", 93)
    assert config.snapshot()["backtest.stock_t1"] is not t1
    config.reset(["backtest.stock_t1", "backtest.default_initial_cash"])
    assert config["backtest.stock_t1"] is t1
    assert config["backtest.default_initial_cash"] == defaults["backtest.default_initial_cash"]
    assert config["runtime.max_turns"] == 93


def test_core_and_host_persistent_changes_have_exactly_one_owner(tmp_path):
    core = init_core(root=tmp_path, workspace="research/work", state="data/private")
    Client(root=tmp_path).settings.update_many({"backtest.slippage": 0.01})
    host = tmp_path / "investorch.toml"
    host.write_text(
        '# preserve old values\n[paths]\nworkspace = "old"\nstate = "retired"\n[backtest]\nslippage = 0.9\n[portfolio_tools]\ndefault_ledger_limit=23\n[cnequity]\nconfig_path="retired.toml"\nmcp_cache_tools_list = false\n'
    )
    legacy = host.read_bytes()
    config = load_config(root=tmp_path)
    initialize(config)
    assert config.workspace_dir == tmp_path / "research/work"
    assert config.state_dir == tmp_path / "data/private"
    assert config["backtest.slippage"] == 0.01
    assert config["portfolio_tools.default_ledger_limit"] == core["portfolio_tools.default_ledger_limit"]
    assert config["cnequity.mcp_cache_tools_list"] is False
    assert config.cnequity_config_path == core.cnequity_config_path
    assert "portfolio_tools.default_ledger_limit" not in config.override_keys()
    assert (config.state_dir / "harness.json").is_file()
    assert not (tmp_path / "retired").exists() and not (tmp_path / "state").exists()
    assert host.read_bytes() == legacy
    receipt = config.update_many(
        {"portfolio_tools.default_ledger_limit": 52, "cnequity.config_path": "config/local.toml"}
    )
    assert receipt["requires_restart"] is True
    assert receipt["fields"]["portfolio_tools.default_ledger_limit"]["applied"] is True
    assert host.read_bytes() == legacy
    core_source = (tmp_path / "core.toml").read_bytes()
    config.update("cnequity.mcp_cache_tools_list", True)
    assert (tmp_path / "core.toml").read_bytes() == core_source
    assert tomllib.loads(host.read_text())["backtest"]["slippage"] == 0.9
    assert "# preserve old values" in host.read_text()
    assert load_config(tmp_path)["portfolio_tools.default_ledger_limit"] == 52
    assert CoreConfig.load(tmp_path)["cnequity.config_path"] == "config/local.toml"
    assert "mcp_cache_tools_list" not in core_source.decode()


def test_composed_update_rejects_mixed_owners_and_invalid_combinations_atomically(tmp_path):
    config = load_config(tmp_path)
    initialize(config)
    Client(root=tmp_path).settings.snapshot()
    before = files(tmp_path)
    changes = {"backtest.slippage": 0.01, "runtime.max_turns": 35}
    with pytest.raises(ConfigError, match="separately"):
        config.update_many(changes)
    with pytest.raises(ConfigError, match="separately"):
        config.reset(list(changes))
    with pytest.raises(ConfigError, match="offline"):
        config.update("paths.state", "other")
    with pytest.raises(ConfigError, match="requires persist"):
        config.update("backtest.rqalpha_bundle_dir", "other", persist=False)
    with pytest.raises(ConfigError):
        config.update("backtest.artifact_dir", "../", persist=False)
    config.update("portfolio_tools.default_ledger_limit", config["portfolio_tools.max_ledger_limit"], persist=False)
    with pytest.raises(ConfigError, match="default_ledger_limit"):
        config.update("portfolio_tools.max_ledger_limit", config["portfolio_tools.default_ledger_limit"] - 1)
    assert files(tmp_path) == before
    assert "backtest" not in config.root_config_path.read_text()


def test_unadopted_and_incomplete_hosts_do_not_recreate_storage(tmp_path):
    legacy = tmp_path / "investorch.toml"
    legacy.write_text("# new credentials will be entered later\n")
    before = files(tmp_path)
    with pytest.raises(ConfigError, match="migrate instance"):
        initialize(load_config(tmp_path))
    assert files(tmp_path) == before
    init_core(root=tmp_path, from_config_only=True)
    config = load_config(tmp_path)
    initialize(config)
    config.sessions_db.unlink()
    before = files(tmp_path)
    with pytest.raises(ConfigError, match=r"sessions\.db"):
        initialize(load_config(tmp_path))
    assert files(tmp_path) == before


def test_lost_business_database_or_config_cannot_become_a_new_instance(tmp_path):
    config = load_config(tmp_path)
    initialize(config)
    config.portfolio_db.unlink()
    before = files(tmp_path)
    with pytest.raises(ConfigError, match="database"):
        initialize(load_config(tmp_path))
    assert files(tmp_path) == before
    (tmp_path / "core.toml").unlink()
    with pytest.raises(ConfigError, match=r"core\.toml"):
        config.snapshot()


def test_host_job_reservations_survive_session_local_and_persistent_changes(tmp_path):
    config = load_config(tmp_path)
    initialize(config)
    host_file = config.root_config_path
    original = host_file.read_bytes()
    with pytest.raises(ConfigError):
        config.update("execution.background_job_dir", "skills/private")
    assert host_file.read_bytes() == original
    config.update("execution.background_job_dir", "shell/private", persist=False)
    assert host_file.read_bytes() == original
    config.update("execution.background_job_dir", "jobs/saved")
    assert load_config(tmp_path).background_job_dir == config.workspace_dir / "jobs/saved"
    excluded = (config.state_dir / "workspace-exclusions.json").read_text()
    assert "shell/private" in excluded and "jobs/saved" in excluded


def test_full_backup_rejects_a_stale_host_projection(tmp_path):
    from investorch_harness.backup import create_backup

    config = load_config(tmp_path / "instance")
    initialize(config)
    config.root_config_path.write_text("# externally changed\n")
    output = tmp_path / "stale.zip"
    with pytest.raises(ConfigError, match="changed"):
        create_backup(config, output)
    assert not output.exists()


def test_manual_edits_require_reload_and_harness_does_not_activate_pending_service_changes(tmp_path):
    config = load_config(tmp_path)
    initialize(config)
    client = Client(root=tmp_path)
    before = config.snapshot()
    path = tmp_path / "core.toml"
    path.write_text(path.read_text() + '\n[backtest]\nmax_workers = 2\nrqalpha_bundle_dir = "other"\n')
    assert config.snapshot()["backtest.max_workers"] == before["backtest.max_workers"]
    assert client.settings.reload()["restart_required"] == ["backtest.rqalpha_bundle_dir"]
    assert config.snapshot()["backtest.max_workers"] == 2
    reopened = load_config(tmp_path)
    initialize(reopened)
    assert reopened.rqalpha_bundle_dir == before.rqalpha_bundle_dir
    assert reopened.pending_restart() == ["backtest.rqalpha_bundle_dir"]
    assert reopened.public(saved=True)["backtest"]["rqalpha_bundle_dir"] == "other"
    client.service.restart()
    with pytest.raises(ConfigError, match="Restart Harness"):
        reopened.snapshot()


def test_worker_settings_require_persistence_and_temporary_inputs_keep_false_and_zero(tmp_path):
    from investorch.api import BacktestOverrides

    config = load_config(tmp_path)
    initialize(config)
    for key, value in (("python_executable", "/example/python"), ("max_workers", 1), ("max_pending", 0)):
        with pytest.raises(ConfigError, match="persist=true"):
            config.update(f"backtest.{key}", value, persist=False)
    settings = Client(root=tmp_path).settings
    before = settings.snapshot()
    temporary = {"backtest.stock_t1": False, "backtest.tax_multiplier": 0.2, "backtest.default_initial_cash": 4321}
    config.update_many(temporary.copy(), persist=False)
    cash, params = config.backtest_inputs(None, BacktestOverrides(tax_multiplier=0))
    assert cash == 4321 and params.stock_t1 is False and params.tax_multiplier == 0
    assert params.stock_min_commission is None
    cash, params = config.backtest_inputs(1234, BacktestOverrides(stock_t1=True))
    assert cash == 1234
    assert params.stock_t1 is True and params.tax_multiplier == 0.2
    after = settings.snapshot()
    saved_before, saved_after = before.saved(), after.saved()
    for key in temporary:
        assert after[key] == before[key], key
        assert saved_after[key] == saved_before[key], key
    config.reset(list(temporary))
    assert config.backtest_inputs(None, None) == (None, None)


def test_live_core_and_disk_paths_must_match_before_writing_host_files(tmp_path):
    original = init_core(root=tmp_path)
    client = Client(root=tmp_path)
    client.service.start()
    other = tmp_path / "alternate"
    other.mkdir()
    original.root_config_path.write_text('format_version = 1\n[paths]\nworkspace = "alternate"\n')
    with pytest.raises(ConfigError, match="paths differ"):
        initialize(load_config(tmp_path))
    assert not list(other.iterdir())
    assert not (original.state_dir / "sessions.db").exists()
    assert not (tmp_path / "investorch.toml").exists()
