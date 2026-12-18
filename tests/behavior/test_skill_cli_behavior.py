from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from shutil import copytree

import pytest

from investorch_harness.config import load_config
from investorch_harness.initializer import initialize
from investorch_harness.skills.domain import SkillRegistration, SkillSource
from investorch_harness.skills.registry import read_registry, write_registry


def test_update_installs_and_repairs_only_builtins_without_model_credentials(tmp_path: Path) -> None:
    root = tmp_path / ".investorch"
    config = load_config(root)
    initialize(config)
    skill = config.workspace_dir / "skills/skill-creator"
    registry = config.state_dir / "skills.json"
    records = read_registry(registry)
    records["skill-creator"] = replace(records["skill-creator"], enabled=False)
    for name, source in (("fork", "created"), ("custom", "external")):
        path = skill.with_name(name)
        copytree(skill, path)
        (path / "SKILL.md").write_text((path / "SKILL.md").read_text().replace("name: skill-creator", f"name: {name}"))
        records[name] = SkillRegistration(name, True, SkillSource(source))
    write_registry(registry, records)
    custom = {p: p.read_bytes() for name in ("fork", "custom") for p in skill.with_name(name).rglob("*") if p.is_file()}
    files = [config.root_config_path, config.root / "core.toml", config.sessions_db, config.portfolio_db]
    before = {p: p.read_bytes() for p in files}
    environment = {**os.environ, "HOME": str(tmp_path)}
    first = subprocess.run(
        [sys.executable, "-m", "investorch_harness", "--update"],
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert first.returncode == 0, first.stderr
    assert "Restart InvestOrch" in first.stdout
    assert "unchanged=6" in first.stdout
    assert {p: p.read_bytes() for p in files} == before
    skill = tmp_path / ".investorch/workspace/skills/skill-creator/SKILL.md"
    original = skill.read_text(encoding="utf-8")
    skill.write_text("modified built-in", encoding="utf-8")

    initialize(load_config(root))
    assert skill.read_text() == "modified built-in"
    before = {p: p.read_bytes() for p in files}
    second = subprocess.run(
        [sys.executable, "-m", "investorch_harness", "--update"],
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert second.returncode == 0, second.stderr
    assert "updated=1" in second.stdout
    assert skill.read_text(encoding="utf-8") == original
    assert read_registry(registry) == records
    assert {p: p.read_bytes() for p in files} == before
    assert {p: p.read_bytes() for p in custom} == custom


def test_update_does_not_rewrite_existing_configuration_or_database(tmp_path: Path) -> None:
    root = tmp_path / ".investorch"
    initialize(load_config(root))
    config = root / "investorch.toml"
    config.write_text('[secrets]\nDEEPSEEK_API_KEY = "unused-secret"\n')
    database = root / "state/portfolio.db"
    database.write_bytes(b"preserve incompatible database")
    result = subprocess.run(
        [sys.executable, "-m", "investorch_harness", "--update"],
        env={**os.environ, "HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert config.read_text() == '[secrets]\nDEEPSEEK_API_KEY = "unused-secret"\n'
    assert database.read_bytes() == b"preserve incompatible database"


@pytest.mark.parametrize("legacy", [True, False])
def test_update_before_binding_writes_nothing(tmp_path: Path, legacy: bool) -> None:
    root = tmp_path / ".investorch"
    if legacy:
        root.mkdir()
        (root / "investorch.toml").write_text('[paths]\nworkspace = "research"\n')
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    result = subprocess.run(
        [sys.executable, "-m", "investorch_harness", "--update"],
        env={**os.environ, "HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert "investorch-agent web" in result.stderr and "investorch migrate instance" in result.stderr
    assert root.exists() == legacy
    assert {p: p.read_bytes() for p in root.rglob("*") if p.is_file()} == before


def test_update_after_core_adoption_requires_a_first_harness_start(tmp_path: Path) -> None:
    config = load_config(tmp_path / ".investorch")
    initialize(config)
    (config.state_dir / "harness.json").unlink()
    skill = config.workspace_dir / "skills/investorch-portfolio/SKILL.md"
    skill.write_text("preserve before binding")
    before = {p: p.read_bytes() for p in config.root.rglob("*") if p.is_file()}

    result = subprocess.run(
        [sys.executable, "-m", "investorch_harness", "--update"],
        env={**os.environ, "HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode != 0
    assert "investorch-agent web" in result.stderr and "--update" in result.stderr
    assert {p: p.read_bytes() for p in config.root.rglob("*") if p.is_file()} == before
    initialize(load_config(config.root))
    assert (config.state_dir / "harness.json").is_file()
    assert skill.read_text() == "preserve before binding"


def test_builtin_collision_is_reported_before_replacing_any_skill(tmp_path: Path) -> None:
    config = load_config(tmp_path / ".investorch")
    initialize(config)
    registry = config.state_dir / "skills.json"
    records = read_registry(registry)
    records["skill-installer"] = SkillRegistration("skill-installer", True, SkillSource("created"))
    write_registry(registry, records)
    (config.workspace_dir / "skills/investorch-portfolio/SKILL.md").write_text("preserve")
    before = {p: p.read_bytes() for p in config.root.rglob("*") if p.is_file()}
    result = subprocess.run(
        [sys.executable, "-m", "investorch_harness", "--update"],
        env={**os.environ, "HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0 and "name collision: skill-installer" in result.stderr
    assert {p: p.read_bytes() for p in config.root.rglob("*") if p.is_file()} == before
