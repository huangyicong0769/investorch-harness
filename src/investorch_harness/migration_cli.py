"""Offline database migrations without starting the application."""

import argparse
import json
import sqlite3
import sys
from dataclasses import asdict
from pathlib import Path

from investorch_harness.config import load_config


def run_migration_cli(args: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="investorch-agent migrate")
    commands = parser.add_subparsers(dest="target", required=True)
    if args[:1] in (["portfolio"], ["instance"]):
        parser.error(f"Use investorch migrate {args[0]} for Core storage.")
    sessions = commands.add_parser("sessions", help="Back up and migrate Session history to include its system prompt")
    sessions.add_argument("--dry-run", action="store_true", help="Inspect without modifying the database or files")
    sessions.add_argument("--root", type=Path, help="Instance root for configuration and Skills")
    sessions.add_argument("--database", type=Path, help="Database path (default: AppConfig sessions_db)")
    options = parser.parse_args(args)
    from investorch_harness.agents.prompts import main_system_prompt
    from investorch_harness.application.skills import SkillOperations
    from investorch_harness.storage.session_migration import migrate_sessions
    from investorch_harness.storage.sessions import SessionFormatError

    def get_system_prompt() -> str:
        config = load_config(root=options.root)
        return main_system_prompt(SkillOperations(config=config).enabled_catalog())

    try:
        config = load_config(root=options.root)
        if options.database is None and not (config.root / "core.toml").is_file():
            parser.error("Adopt this instance with investorch migrate instance before locating sessions.db.")
        path = options.database or config.sessions_db
        result = migrate_sessions(path, get_system_prompt=get_system_prompt, dry_run=options.dry_run)
    except (SessionFormatError, sqlite3.Error, OSError, ValueError) as exc:
        print(f"Session migration failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    print(json.dumps(asdict(result), indent=2))
