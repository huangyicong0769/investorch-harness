import argparse
import asyncio
import json
import shlex
import sys
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path

from investorch_harness.config import ConfigError, load_config


@dataclass(frozen=True)
class StartupOptions:
    update: bool = False
    plain: bool = False
    root: Path | None = None


@dataclass(frozen=True)
class WebOptions:
    port: int | None
    root: Path | None = None


def _instance_root(value: str) -> Path:
    if not value.strip():
        raise argparse.ArgumentTypeError("Supply a nonempty instance directory")
    return Path(value).expanduser().resolve()


def _add_root(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--root", type=_instance_root, metavar="DIR", help="Use this Core instance (default: ~/.investorch)"
    )


def parse_startup_args(argv: list[str] | None = None) -> StartupOptions:
    parser = argparse.ArgumentParser(
        prog="investorch-agent",
        description="Run InvestOrch Agent.",
        epilog="Other commands: investorch-agent web, doctor, upgrade check, backup, migrate sessions. Use investorch for investment commands.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"investorch-harness {version('investorch-harness')} (investorch {version('investorch')})",
    )
    parser.add_argument("--update", action="store_true", help="Update bundled built-in Skills and exit.")
    parser.add_argument(
        "--plain", action="store_true", help="Use the verbose plain console instead of the Textual workspace."
    )
    _add_root(parser)
    args = parser.parse_args(argv)
    return StartupOptions(update=args.update, plain=args.plain, root=args.root)


def _web_port(value: str) -> int:
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("port must be an integer") from exc
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return port


def parse_web_args(argv: list[str] | None = None) -> WebOptions:
    parser = argparse.ArgumentParser(
        prog="investorch-agent web", description="Run the local InvestOrch Agent Web interface."
    )
    parser.add_argument(
        "--port", type=_web_port, help="Override the AppConfig web.default_port value for this process."
    )
    _add_root(parser)
    args = parser.parse_args(argv)
    return WebOptions(port=args.port, root=args.root)


def run_web_cli(args: list[str]) -> None:
    from investorch_harness.web import run_web

    options = parse_web_args(args)
    run_web(port=options.port, root=options.root)


def run_diagnostics_cli(args: list[str], *, upgrade: bool = False) -> None:
    from investorch_harness.diagnostics import doctor_checks, doctor_exit_code

    parser = argparse.ArgumentParser(prog="investorch-agent upgrade" if upgrade else "investorch-agent doctor")
    options_parser = parser
    if upgrade:
        commands = parser.add_subparsers(dest="command", required=True)
        options_parser = commands.add_parser("check", help="Inspect upgrade readiness without modifying local state")
    options_parser.add_argument("--root", type=Path, help="Inspect an explicit root directory")
    options_parser.add_argument("--json", action="store_true", help="Print a machine-readable report")
    options = parser.parse_args(args)
    checks = doctor_checks(root=options.root, upgrade=upgrade)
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


def entrypoint() -> None:
    if len(sys.argv) >= 2 and sys.argv[1] in ("doctor", "upgrade"):
        run_diagnostics_cli(sys.argv[2:], upgrade=sys.argv[1] == "upgrade")
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "backup":
        from investorch_harness.backup_cli import run_backup_cli

        run_backup_cli(sys.argv[2:])
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "migrate":
        from investorch_harness.migration_cli import run_migration_cli

        run_migration_cli(sys.argv[2:])
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "data":
        raise SystemExit("Use investorch data to manage the optional data provider.")
    if len(sys.argv) >= 2 and sys.argv[1] == "web":
        run_web_cli(sys.argv[2:])
        return

    startup_options = parse_startup_args()
    root = startup_options.root
    location = f" --root {shlex.quote(str(root))}" if root else ""
    if startup_options.update:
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
        asyncio.run(run_app(plain=startup_options.plain, root=root))
    except ConfigError as exc:
        raise SystemExit(f"{exc} Run investorch-agent doctor{location} for details.") from None
