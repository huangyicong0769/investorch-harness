"""Exercise both backup scopes with disposable data and the installed entry points."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import sys
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from investorch.api import create_backup as create_core_backup
from investorch.api import init_core, open_core, verify_backup

from investorch_harness.config import load_config
from investorch_harness.initializer import initialize
from investorch_harness.journal import SessionJournal
from investorch_harness.skills.domain import SkillRegistration, SkillSource
from investorch_harness.skills.registry import read_registry, write_registry
from investorch_harness.storage import (
    add_session_related_portfolio_ids,
    create_session,
    get_session_related_portfolio_ids,
)

SENTINEL = "fixture-credential-27"
JOB_OUTPUT = "private-host-job-log"
WORK = "studies/market"
STATE = "private/book"


def files_digest(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*")
        if path.is_file()
    }


def backup_cli(home: Path, *arguments: object) -> dict:
    result = subprocess.run(
        [sys.executable, "-m", "investorch_harness", "backup", *map(str, arguments)],
        env={**os.environ, "HOME": str(home)},
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert SENTINEL not in result.stdout + result.stderr
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def archive_contents(path: Path) -> bytes:
    with ZipFile(path) as archive:
        return b"\n".join(archive.read(name) for name in archive.namelist())


async def qualify(base: Path) -> dict:
    home = base / "empty"
    home.mkdir()
    root = base / "source"
    core = init_core(root=root, workspace=WORK, state=STATE)
    config = load_config(root)
    initialize(config)
    config.update("secrets.FIXTURE_KEY", SENTINEL)
    config.mcp_config_path.write_text(f"# fake MCP token {SENTINEL}\n")
    config.update("execution.background_job_dir", "host-output/persisted")
    for location in [config.background_job_dir, config.workspace_dir / "host-output/temporary"]:
        if location != config.background_job_dir:
            config.update("execution.background_job_dir", "host-output/temporary", persist=False)
        assert config.background_job_dir == location
        location.mkdir(parents=True)
        (location / "job.log").write_text(JOB_OUTPUT)
    strategy = config.workspace_dir / "example.py"
    strategy.write_text("def init(context): pass\n")
    result = config.backtest_artifact_dir / "2025-study" / "result.json"
    result.parent.mkdir(parents=True)
    result.write_text('{"status":"previous-study"}\n')
    registry_path = config.state_dir / "skills.json"
    records = read_registry(registry_path)
    records["skill-creator"] = replace(records["skill-creator"], enabled=False)
    records["local-study"] = SkillRegistration("local-study", True, SkillSource("created"))
    custom = config.workspace_dir / "skills/local-study"
    custom.mkdir()
    (custom / "SKILL.md").write_text(
        "---\nname: local-study\nversion: 1.0.0\ndescription: Local study\n---\nRecord a note.\n"
    )
    write_registry(registry_path, records)
    (config.workspace_dir / "MEMORY.md").write_text("Original workspace note.\n")

    portfolio = await core.portfolios.create(name="Synthetic", base_currency="CNY")
    await core.portfolios.record_cash_flow(portfolio.id, amount=Decimal("1234.5000"), source="agent")
    ledger = await core.portfolios.list_ledger(portfolio.id)
    session = "study-session"
    assert create_session(config.sessions_db, session, system_prompt="Keep this exact instruction.")
    assert add_session_related_portfolio_ids(config.sessions_db, session, [portfolio.id]) == (portfolio.id,)
    journal = SessionJournal(config.session_journal_dir, ZoneInfo("UTC"))
    await journal.record_user_message(session, "Inspect this study.")
    original_journal = files_digest(config.session_journal_dir)

    baseline = files_digest(root)
    public = base / "business.zip"
    create_core_backup(core.config, public)
    assert verify_backup(public)["scope"] == "core"
    public_contents = archive_contents(public)
    for marker in (SENTINEL, JOB_OUTPUT, "Original workspace note.", "study-session", "local-study"):
        assert marker.encode() not in public_contents
    assert strategy.read_bytes() in public_contents and result.read_bytes() in public_contents

    for sensitive in (False, True):
        archive = base / f"host-{sensitive}.zip"
        destination = base / f"recovered-{sensitive}"
        extra = ["--include-sensitive-config"] if sensitive else []
        output = backup_cli(home, "create", "--root", root, "--output", archive, *extra)
        assert output["manifest"]["scope"] == "full" and output["manifest"]["format_version"] == 2
        verified = backup_cli(home, "verify", archive)
        assert verified["verified"] and verified["manifest"] == output["manifest"]
        contents = archive_contents(archive)
        assert (SENTINEL.encode() in contents) is sensitive
        assert JOB_OUTPUT.encode() not in contents
        restored = backup_cli(home, "restore", archive, "--destination", destination)
        assert restored["restored"] and restored["manifest"] == verified["manifest"]
        recovered = load_config(destination)
        assert recovered.state_dir == destination / STATE and recovered.workspace_dir == destination / WORK
        assert (SENTINEL in recovered.secret_values()) is sensitive
        assert recovered.mcp_config_path.exists() is sensitive
        assert (recovered.state_dir / "harness.json").is_file()
        assert get_session_related_portfolio_ids(recovered.sessions_db, session) == (portfolio.id,)
        assert files_digest(recovered.session_journal_dir) == original_journal
        assert read_registry(recovered.state_dir / "skills.json") == records
        assert files_digest(recovered.workspace_dir / "skills") == files_digest(config.workspace_dir / "skills")
        assert (recovered.workspace_dir / "MEMORY.md").read_text() == "Original workspace note.\n"
        assert (recovered.workspace_dir / strategy.name).read_bytes() == strategy.read_bytes()
        assert (recovered.backtest_artifact_dir / "2025-study/result.json").read_bytes() == result.read_bytes()
        recovered_core = open_core(root=destination)
        assert await recovered_core.portfolios.list_ledger(portfolio.id) == ledger
        assert (await recovered_core.portfolios.get_state(portfolio.id)).cash["CNY"] == Decimal("1234.5000")
        assert files_digest(root) == baseline
    assert not (home / ".investorch").exists()
    return {
        "status": "passed",
        "scopes": ["core", "full"],
        "host_modes": ["redacted", "sensitive"],
        "source_unchanged": True,
        "session_links": 1,
        "ledger_entries": len(ledger),
        "host_skills": len(records),
        "excluded_job_directories": 2,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path)
    options = parser.parse_args()
    with TemporaryDirectory(prefix="harness-storage-") as temporary:
        report = asyncio.run(qualify(Path(temporary).resolve()))
    encoded = json.dumps(report, indent=2) + "\n"
    if options.evidence_dir:
        options.evidence_dir.mkdir(parents=True, exist_ok=True)
        (options.evidence_dir / "storage.json").write_text(encoded)
    print(encoded, end="")


if __name__ == "__main__":
    main()
