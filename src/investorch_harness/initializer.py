from __future__ import annotations

import os
import shlex
from importlib.resources import files
from pathlib import Path

from investorch.api import Client, InstanceError, PortfolioStorageError, ServiceError, init_core, open_instance
from investorch.api import ConfigError as CoreConfigError

from investorch_harness.config import AppConfig, ConfigError
from investorch_harness.skills.bundled import initialize_skills
from investorch_harness.storage import init_session_metadata

MCP_CONFIG_TEMPLATE = """# Local MCP server configuration.
"""


MARKER = '{"format_version": 1}\n'


def previous_host(config: AppConfig) -> bool:
    """Recognize host evidence independently of standalone Core ledgers."""
    return (
        any(
            (config.state_dir / name).exists()
            for name in ("harness.json", "skills.json", "sessions.db-wal", "sessions.db-shm", "sessions.db-journal")
        )
        or config.session_journal_dir.exists()
        or config.mcp_config_path.exists()
        or config.log_path.exists()
        or (not (config.root / "core.toml").exists() and config.portfolio_db.exists())
    )


def check_host_state(config: AppConfig) -> None:
    """Reject a partial or damaged installation before creating any host files."""
    marker = config.state_dir / "harness.json"
    for path in (config.sessions_db, config.session_journal_dir, config.state_dir / "skills.json"):
        if path.is_symlink() and not path.exists():
            raise ConfigError(f"Missing target for {path.name}. Restore the original host state.")
    if marker.is_symlink() or (marker.exists() and (not marker.is_file() or marker.read_bytes() != MARKER.encode())):
        raise ConfigError("Unrecognized harness.json. Verify the installation and restore a matching backup.")
    if config.sessions_db.exists():
        if not config.sessions_db.is_file() or config.sessions_db.stat().st_size < 100:
            raise ConfigError("Invalid sessions.db. Restore a verified full backup.")
    elif previous_host(config):
        raise ConfigError("Existing host state is missing sessions.db. Restore a verified full backup.")
    if config.session_journal_dir.exists() and not config.session_journal_dir.is_dir():
        raise ConfigError("The Session journal directory is invalid. Check the configured paths.")


def initialize(config: AppConfig) -> bool:
    """
    Initialize persistent local InvestOrch Agent state.

    Returns True when root/investorch.toml is created, so the caller can ask the user to configure required secrets before continuing.
    """
    check_host_state(config)
    try:
        if (config.root / "core.toml").exists():
            core = open_instance(config.root)
        elif config.root.exists() and any(config.root.iterdir()):
            location = shlex.quote(str(config.root))
            raise ConfigError(
                f"Existing files found. Stop all writers and run investorch migrate instance --dry-run --root {location}. "
                f"For a new root containing only investorch.toml, use investorch init --from-config-only --root {location}."
            )
        else:
            core = init_core(root=config.root)
        config.bind_core(core)
        # Check the live binding before materializing any host files. On-disk
        # paths may have changed while an older service still owns this Root.
        client = Client(root=config.root)
        if client.service.status()["state"] != "stopped":
            config.bind_service(client.settings.snapshot())
        config.reserve_job_directory(config["execution.background_job_dir"])
    except (InstanceError, CoreConfigError, PortfolioStorageError, ServiceError) as exc:
        raise ConfigError(str(exc)) from None

    root_config_created = config.ensure_local_file()

    _ensure_file(config.mcp_config_path, MCP_CONFIG_TEMPLATE, private=True)

    _ensure_directory(config.log_dir, name="logs", private=True)
    _ensure_directory(config.session_journal_dir, name="session journals", private=True)

    # Session schema initialization is idempotent.
    init_session_metadata(config.sessions_db)

    memory_template = files("investorch_harness.resources").joinpath("MEMORY.md.template").read_text(encoding="utf-8")
    _ensure_file(config.workspace_dir / "MEMORY.md", memory_template)
    initialize_skills(config)
    _ensure_file(config.state_dir / "harness.json", MARKER, private=True)

    return root_config_created


def _ensure_directory(path: Path, *, name: str, private: bool = False) -> None:
    if path.exists():
        if not path.is_dir():
            raise ConfigError(f"{name} is not a directory: {path}")
    else:
        path.mkdir(parents=True, exist_ok=True)

    if private and os.name == "posix":
        path.chmod(0o700)


def _ensure_file(
    path: Path,
    content: str,
    *,
    private: bool = False,
) -> bool:
    if path.exists():
        if not path.is_file():
            raise ConfigError(f"Expected a file: {path}")

        return False

    path.parent.mkdir(parents=True, exist_ok=True)

    path.write_text(content, encoding="utf-8")

    if private and os.name == "posix":
        path.chmod(0o600)

    return True
