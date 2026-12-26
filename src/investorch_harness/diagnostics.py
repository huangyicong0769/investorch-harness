"""Offline diagnostics shared by CLI and Web, without application initialization."""

from __future__ import annotations

import os
import platform
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from investorch.api import doctor_checks as core_diagnostics

from investorch_harness.config import REQUIRED_AGENT_ROLES, AppConfig, ConfigError, load_config
from investorch_harness.initializer import check_host_state
from investorch_harness.mcp import read_mcp_server_configs
from investorch_harness.skills.bundled import BUNDLED_ROOT
from investorch_harness.skills.registry import read_registry
from investorch_harness.skills.validation import validate_skill
from investorch_harness.storage.sessions import SessionFormatError, require_session_format


def doctor_exit_code(checks: list[dict[str, Any]]) -> int:
    """Return 0 for healthy/disabled, 1 for warning/unknown, and 2 for errors."""
    if any(check["status"] == "error" for check in checks):
        return 2
    return int(any(check["status"] in ("warning", "unknown") for check in checks))


def doctor_checks(root: Path | None = None, upgrade: bool = False) -> list[dict[str, Any]]:
    """Inspect local files without writes, network probes, or a running Agent."""
    root = (root or Path.home() / ".investorch").expanduser().resolve()
    checked_at = datetime.now(UTC).isoformat()
    checks: list[dict[str, Any]] = []

    def add(code: str, status: str, summary: str, detail: str = "", remediation: str = "", **metrics: Any) -> None:
        checks.append(
            dict(
                code=code,
                status=status,
                summary=summary,
                detail=detail,
                remediation=remediation,
                checked_at=checked_at,
                **metrics,
            )
        )

    try:
        package_version = version("investorch-harness")
    except PackageNotFoundError:
        package_version = "unknown"
    add(
        "package",
        "ok" if package_version != "unknown" else "warning",
        f"InvestOrch Harness {package_version}",
        f"Python {platform.python_version()}",
    )
    static = Path(__file__).parent / "web" / "static" / "index.html"
    add(
        "web_assets",
        "ok" if static.is_file() else "error",
        "WebUI assets available" if static.is_file() else "WebUI assets missing",
        remediation="Reinstall a complete investorch-harness package." if not static.is_file() else "",
    )
    for check in core_diagnostics(root=root):
        code = check["code"]
        checks.append({**check, "code": f"core_{code}" if code in {"config", "package", "filesystem"} else code})
    config = None
    local = root / "investorch.toml"
    try:
        config = load_config(root=root)
        missing = config.readiness()
        add(
            "config",
            "warning" if missing else "ok",
            "Setup required" if missing else "Configuration is valid",
            "Required model settings are incomplete." if missing else "Schema validation passed.",
            "Run investorch-agent web to complete Setup." if missing else "",
        )
        configured = {}
        public = config.public()
        for role, agent in public["agents"].items():
            connection_id = agent["model"]
            if not connection_id and role not in REQUIRED_AGENT_ROLES:
                continue
            connection = public["models"].get(connection_id)
            reference = (
                connection["credentials"]
                if connection and connection["type"] == "chatgpt"
                else connection["api_key_secret"]
                if connection
                else None
            )
            configured[role] = bool(reference and config.secret_status().get(reference))
        add(
            "credentials",
            "ok" if all(configured.values()) else "warning",
            "Model credential presence",
            "Offline credential presence only; token validity, account eligibility and provider connectivity are untested.",
            configured=configured,
        )
    except (ConfigError, OSError, ValueError, TypeError) as exc:
        # AppConfig's structured errors exclude raw inputs and validation context.
        # Never stringify an arbitrary parser or filesystem exception here.
        errors = exc.errors if isinstance(exc, ConfigError) else []
        add(
            "config",
            "error",
            "Configuration cannot be read or validated",
            "; ".join(f"{error['path']}: {error['message']}" for error in errors)
            if errors
            else "Check Local TOML syntax, readability and configured paths.",
            f"Repair {local}, preserving existing values, or restore a known-good offline backup; then rerun investorch-agent doctor.",
            path=str(local),
            errors=errors,
        )
        add("credentials", "unknown", "Credential presence unavailable", "Repair configuration first.")

    if config is None:
        for code in ("sessions", "journal", "skills", "mcp", "filesystem"):
            add(
                code,
                "unknown",
                "Check skipped because configured paths are unavailable",
                remediation="Repair configuration and run investorch-agent doctor again.",
            )
    else:
        _storage_checks(config, add)
        _skill_checks(config.state_dir / "skills.json", config.workspace_dir / "skills", add)
        _integration_checks(config, add)
        inaccessible = []
        missing_paths = []
        for label, path in (("logs", config.log_dir),):
            if not path.exists():
                missing_paths.append(label)
            elif not path.is_dir() or not os.access(path, os.R_OK | os.W_OK | os.X_OK):
                inaccessible.append(label)
        add(
            "filesystem",
            "error" if inaccessible else "warning" if missing_paths else "ok",
            "Local directory accessibility",
            "Permissions inspected without creating probe files.",
            "Check directory permissions or complete Setup." if inaccessible or missing_paths else "",
            missing=missing_paths,
            inaccessible=inaccessible,
        )
    if upgrade:
        status = doctor_exit_code(checks)
        add(
            "upgrade",
            "error" if status == 2 else "warning" if status == 1 else "ok",
            "Upgrade blocked by errors"
            if status == 2
            else "Review warnings before upgrading"
            if status == 1
            else "Local upgrade checks passed",
            "This preflight did not modify local state or test network connectivity.",
            "Stop all clients and Core Service, create and verify an offline backup, follow migration and Skill update guidance, then restart. "
            "Use investorch migrate instance or investorch migrate portfolio for Core. Use investorch-agent migrate sessions for the host.",
        )
    return checks


def _storage_checks(config: AppConfig, add: Any) -> None:
    directory = config.session_journal_dir
    if (directory.exists() or directory.is_symlink()) and not directory.is_dir():
        add("journal", "error", "Invalid Session journal directory", remediation="Restore a verified full backup.")
    elif not directory.exists():
        add(
            "journal",
            "warning",
            "Session journal directory is missing",
            remediation="Review Setup or restore the directory.",
        )
    else:
        files = list(directory.glob("*.jsonl"))
        invalid = sum(path.is_symlink() or not path.is_file() or not os.access(path, os.R_OK) for path in files)
        add(
            "journal",
            "error" if invalid else "ok",
            "Session journal file accessibility",
            files=len(files),
            invalid=invalid,
        )
    path = config.sessions_db
    try:
        check_host_state(config)
        if not path.exists():
            add(
                "sessions",
                "warning",
                "Host has not been initialized",
                remediation="Run investorch-agent web to complete Setup.",
            )
            return
        path = path.resolve()
        with path.open("rb") as stream:
            header = stream.read(20)
        if header[18:20] == b"\x02\x02" or any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-journal")):
            add(
                "sessions",
                "unknown",
                "Live or WAL Session database check skipped",
                "A read-only SQLite connection can modify sidecars.",
                "Stop writers before inspecting a backup of this database.",
            )
            return
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1)) as connection:
            if connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise sqlite3.DatabaseError("Integrity check failed")
            require_session_format(connection)
            connection.execute("SELECT session_id, created_at, updated_at FROM agent_sessions LIMIT 0")
            connection.execute("SELECT session_id, message_data FROM agent_messages LIMIT 0")
            connection.execute("SELECT session_id, title, archived_at FROM extra_session_metadata LIMIT 0")
            connection.execute("SELECT session_id, branch_from_session_id FROM session_lineage LIMIT 0")
        add("sessions", "ok", "Session schema and basic integrity passed")
    except (ConfigError, SessionFormatError) as exc:
        add("sessions", "error", str(exc))
    except (OSError, sqlite3.Error):
        add(
            "sessions",
            "error",
            "Session database cannot be read or its schema is invalid",
            remediation="Restore a verified full backup or inspect a copy offline with the original application version.",
        )


def _skill_checks(registry: Path, root: Path, add: Any) -> None:
    if not registry.exists():
        add(
            "skills",
            "warning",
            "Skill registry is missing",
            remediation="Complete Setup or restore the registry from backup.",
        )
        return
    try:
        records = read_registry(registry)
        missing, invalid, drift = [], [], []
        for name, record in records.items():
            installed = root / name
            if not installed.exists():
                missing.append(name)
                continue
            try:
                skill = validate_skill(installed, source_type=record.source.type)
                if record.source.type == "builtin":
                    bundled = BUNDLED_ROOT / name
                    expected = validate_skill(bundled, source_type="builtin")
                    if skill.files != expected.files or any(
                        (installed / file).read_bytes() != (bundled / file).read_bytes() for file in expected.files
                    ):
                        drift.append(name)
            except (ValueError, OSError):
                invalid.append(name)
        for bundled in BUNDLED_ROOT.iterdir():
            if bundled.is_dir() and bundled.name not in records:
                missing.append(bundled.name)
        add(
            "skills",
            "warning" if missing or invalid or drift else "ok",
            "Installed Skill inspection",
            "Content comparison includes files, independent of version strings.",
            "Run investorch-agent --update explicitly for managed built-ins; repair custom Skills or restore missing files."
            if missing or invalid or drift
            else "",
            enabled=sum(record.enabled for record in records.values()),
            missing=missing,
            invalid=invalid,
            builtin_drift=drift,
        )
    except (ValueError, OSError):
        add(
            "skills",
            "error",
            "Skill registry or package resources are invalid",
            remediation="Restore the Skill registry or reinstall the package; do not delete custom Skills.",
        )


def _integration_checks(config: Any, add: Any) -> None:
    try:
        servers = read_mcp_server_configs(config.mcp_config_path)
        enabled = sum(server.get("enabled", True) for server in servers)
        add(
            "mcp",
            "unknown" if enabled else "disabled",
            "MCP configuration valid; connections not tested" if enabled else "No enabled MCP servers",
            enabled=enabled,
            configured=len(servers),
        )
    except (OSError, ValueError, TypeError, NotImplementedError):
        add(
            "mcp",
            "error",
            "MCP configuration is invalid",
            remediation="Repair mcp.toml in Settings Integrations; no server connection was attempted.",
        )
