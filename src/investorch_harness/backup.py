"""Supply the host projection to Core's offline backup implementation."""

from __future__ import annotations

from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlsplit

import tomlkit
from investorch.api import (
    BackupError as BackupError,
)
from investorch.api import (
    HostBackup,
)
from investorch.api import (
    create_backup as core_backup,
)
from investorch.api import (
    restore_backup as restore_backup,
)
from investorch.api import (
    verify_backup as verify_backup,
)

from investorch_harness.config import AppConfig, is_core_key


def _safe_config(config: AppConfig) -> bytes:
    effective = config.public(saved=True)
    local: dict = {}
    for key in config.override_keys():
        parts = key.split(".")
        if parts[0] == "secrets" or key == "paths.root" or is_core_key(key):
            continue
        value = effective
        for part in parts:
            value = value[part]
        if value is None:
            continue
        if key.endswith(".base_url") and isinstance(value, str):
            try:
                url = urlsplit(value)
                if url.username or url.password or url.query or url.fragment:
                    continue
            except ValueError:
                continue
        target = local
        for part in parts[:-1]:
            target = target.setdefault(part, {})
        target[parts[-1]] = value
    return tomlkit.dumps(local).encode("utf-8")


def create_backup(
    config: AppConfig, output: Path, *, include_sensitive_config: bool = False, exclude_artifacts: bool = False
) -> dict:
    """Back up both owners in a single maintenance window."""
    host = HostBackup(
        safe_config=_safe_config(config),
        background_job_dir=config.background_job_dir,
        version=version("investorch-harness"),
    )
    return core_backup(
        config.backup_config(),
        output,
        host=host,
        include_sensitive_config=include_sensitive_config,
        exclude_artifacts=exclude_artifacts,
    )
