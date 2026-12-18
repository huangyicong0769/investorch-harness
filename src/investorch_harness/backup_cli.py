"""Standalone offline backup commands."""

import argparse
import json
import sys
from pathlib import Path

from investorch.api import ConfigError as CoreConfigError
from investorch.api import InstanceError

from investorch_harness.backup import BackupError, create_backup, restore_backup, verify_backup
from investorch_harness.config import ConfigError, load_config


def run_backup_cli(arguments: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="investorch-agent backup")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="Back up an offline InvestOrch root")
    create.add_argument("--root", type=Path, help="Explicit root directory, for example an isolated recovery fixture")
    create.add_argument("--output", required=True, type=Path)
    create.add_argument("--include-sensitive-config", action="store_true")
    create.add_argument("--exclude-artifacts", action="store_true")
    verify = commands.add_parser("verify", help="Verify archive integrity without loading application configuration")
    verify.add_argument("archive", type=Path)
    restore = commands.add_parser("restore", help="Restore a verified backup to a new empty root")
    restore.add_argument("archive", type=Path)
    restore.add_argument("--destination", type=Path, required=True)
    options = parser.parse_args(arguments)
    try:
        if options.command == "restore":
            manifest = restore_backup(options.archive, options.destination)
            print(json.dumps(dict(restored=True, manifest=manifest), indent=2))
            return
        if options.command == "verify":
            manifest = verify_backup(options.archive)
            print(json.dumps(dict(verified=True, manifest=manifest), indent=2))
            print(
                "Archive integrity passed; external model and market-data connectivity has not been verified.",
                file=sys.stderr,
            )
            return
        print("Offline backup: stop all InvestOrch clients and other writers before continuing.", file=sys.stderr)
        if options.include_sensitive_config:
            print("Warning: this unencrypted backup will contain raw configuration credentials.", file=sys.stderr)
        result = create_backup(
            load_config(options.root),
            options.output,
            include_sensitive_config=options.include_sensitive_config,
            exclude_artifacts=options.exclude_artifacts,
        )
        for warning in result["manifest"]["warnings"]:
            print(warning, file=sys.stderr)
        print(json.dumps(result, indent=2))
    except (BackupError, ConfigError, CoreConfigError, InstanceError, OSError) as exc:
        print(f"Backup failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
