"""Select the Agent client or an offline operation without launching Core's CLI."""

from __future__ import annotations

import argparse
import asyncio
import json
import shlex
import sys
from importlib.metadata import version
from pathlib import Path

from investorch_harness import backup_cli, migration_cli
from investorch_harness.config import ConfigError, load_config


def _instance_root(value: str) -> Path:
    try:
        root = Path(value).expanduser()
        if not root.is_absolute() or root.is_symlink() or (root.exists() and not root.is_dir()):
            raise ValueError
        return root.resolve()
    except (OSError, RuntimeError, ValueError) as error:
        raise argparse.ArgumentTypeError("Supply an absolute instance directory without a symbolic link") from error


def _web_port(value: str) -> int:
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("port must be an integer") from exc
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return port


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, accepts_root=True, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)
        if not accepts_root:
            return
        self.add_argument(
            "--root",
            type=_instance_root,
            default=argparse.SUPPRESS,
            metavar="DIR",
            help="Absolute instance directory (default ~/.investorch)",
        )


def _parser() -> Parser:
    parser = Parser(
        prog="investorch-agent",
        description="Start the InvestOrch Agent TUI or manage a full instance.",
        epilog="Use investorch for portfolio records, backtests, business settings, data and Core migrations.",
    )
    parser.set_defaults(root=None)
    parser.add_argument(
        "--version",
        action="version",
        version=f"investorch-harness {version('investorch-harness')} (investorch {version('investorch')})",
    )
    startup = parser.add_mutually_exclusive_group()
    startup.add_argument("--update", action="store_true", help="Update managed built-in Skills and exit")
    startup.add_argument("--plain", action="store_true", help="Start the plain console instead of the TUI")
    commands = parser.add_subparsers(dest="command")
    web = commands.add_parser("web", help="Run the local Web client")
    web.add_argument("--port", type=_web_port, help="Override web.default_port for this process")
    doctor = commands.add_parser("doctor", help="Check the full instance offline")
    upgrade = commands.add_parser("upgrade", help="Check upgrade requirements")
    check = upgrade.add_subparsers(dest="action", required=True).add_parser(
        "check", help="Check the full instance without modifying it"
    )
    for command in (doctor, check):
        command.add_argument("--json", action="store_true", help="Print a machine-readable report")
    backup_cli.add_commands(commands)
    migration_cli.add_commands(commands)
    return parser


def _diagnose(options: argparse.Namespace) -> None:
    from investorch_harness.diagnostics import doctor_checks, doctor_exit_code

    checks = doctor_checks(root=options.root, upgrade=options.command == "upgrade")
    exit_code = doctor_exit_code(checks)
    if options.json:
        print(json.dumps(dict(scope="full", checks=checks, exit_code=exit_code), indent=2))
    else:
        print("InvestOrch Harness and Core (full instance)")
        for check in checks:
            print(f"[{check['status'].upper()}] {check['code']}: {check['summary']}")
            for field in ("detail", "remediation"):
                if check.get(field):
                    print(f"  {check[field]}")
        print(f"Exit status: {exit_code} (0: healthy/disabled, 1: warning/unknown, 2: error)")
    raise SystemExit(exit_code)


def _startup(options: argparse.Namespace) -> None:
    root = options.root
    location = f" --root {shlex.quote(str(root))}" if root else ""
    if options.update:
        from investorch_harness.initializer import check_host_state
        from investorch_harness.skills.bundled import update_builtins

        try:
            config = load_config(root=root)
            required = (config.root / "core.toml", config.state_dir / "harness.json", config.sessions_db)
            if not all(path.is_file() for path in required):
                raise ConfigError(
                    "A bound Harness instance is required. For legacy data, back up offline and run "
                    f"investorch migrate instance --dry-run{location}. Restore any missing Session database. "
                    f"Open investorch-agent web{location} or investorch-agent --plain{location} once to bind this instance. "
                    f"Stop the client before running investorch-agent --update{location}."
                )
            check_host_state(config)
            result = update_builtins(config)
        except (ValueError, OSError) as exc:
            raise SystemExit(f"Skill update failed: {exc}") from None
        print(
            f"Built-in Skills updated: installed={result['installed']} "
            f"updated={result['updated']} unchanged={result['unchanged']}"
        )
        print("Restart InvestOrch to use the updated Skill catalog.")
        return

    from investorch_harness.app import run_app

    try:
        asyncio.run(run_app(plain=options.plain, root=root))
    except ConfigError as exc:
        raise SystemExit(f"{exc} Run investorch-agent doctor{location} for details.") from None


def main(argv: list[str]) -> None:
    parser = _parser()
    for flag in ("--root", "--database"):
        if sum(arg == flag or arg.startswith(f"{flag}=") for arg in argv) > 1:
            parser.error(f"Provide {flag} only once.")

    # Only identify the command for guidance. Never forward untrusted arguments
    # to a different executable or substitute a migration on the default root.
    words = iter(argv)
    command = []
    for word in words:
        if word == "--root":
            next(words, None)
        elif not word.startswith("--root="):
            command.append(word)
            if command[0] != "migrate" or len(command) == 2:
                break
    if command and command[0] in {"portfolio", "backtest", "config", "init", "data", "version"}:
        parser.error(f"Use the Core command investorch {command[0]}. See investorch --help.")
    if command in (["migrate", "portfolio"], ["migrate", "instance"]):
        parser.error(f"See investorch migrate {command[1]} --help. Keep your original paths and start with --dry-run.")

    options = parser.parse_args(argv)
    if options.command and (options.plain or options.update):
        parser.error("--plain and --update are standalone modes.")
    if options.command is None:
        _startup(options)
    elif options.command == "web":
        from investorch_harness.web import run_web

        run_web(port=options.port, root=options.root)
    elif options.command in {"doctor", "upgrade"}:
        _diagnose(options)
    elif options.command == "backup":
        if options.action != "create" and options.root is not None:
            parser.error("Archive verification and restore use explicit paths. Omit --root.")
        backup_cli.execute(options)
    elif options.command == "migrate":
        migration_cli.execute(options)


def entrypoint() -> None:
    main(sys.argv[1:])
