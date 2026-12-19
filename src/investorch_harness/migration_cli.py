"""Offline database migrations without starting the application."""

import argparse
import json
import sqlite3
import sys
from dataclasses import asdict
from pathlib import Path

from investorch_harness.config import load_config


def add_commands(parent) -> None:
    parser = parent.add_parser("migrate", help="Preflight or migrate Session history offline")
    commands = parser.add_subparsers(dest="action", required=True)
    sessions = commands.add_parser("sessions", help="Back up and migrate Session history to include its system prompt")
    sessions.add_argument("--dry-run", action="store_true", help="Inspect without modifying the database or files")
    sessions.add_argument("--database", type=Path, help="Database path (default: AppConfig sessions_db)")


def execute(options: argparse.Namespace) -> None:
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
            raise ValueError("Adopt this instance with investorch migrate instance before locating sessions.db.")
        path = options.database or config.sessions_db
        result = migrate_sessions(path, get_system_prompt=get_system_prompt, dry_run=options.dry_run)
    except (SessionFormatError, sqlite3.Error, OSError, ValueError) as exc:
        print(f"Session migration failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    print(json.dumps(asdict(result), indent=2))
