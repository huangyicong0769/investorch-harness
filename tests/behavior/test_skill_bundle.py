"""Check the host adapter with small, independently generated input archives."""

import hashlib
import json
import stat
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import pytest

from scripts.bundle_skills import (
    IMPORTED,
    LOCK,
    MAPPINGS,
    OPERATIONS,
    digest,
    promote_version,
    read_archive,
    stage,
)


def sample_archive(path: Path, *, corrupt: bool = False, omitted: str | None = None, maintenance: bool = False) -> str:
    manifest = {"format_version": 1, "version": "8.2.1", "skills": {"unrelated": {}}}
    with ZipFile(path, "w") as archive:
        archive.writestr("unrelated-resource.txt", b"not for this host")
        for name in IMPORTED:
            if name == omitted:
                continue
            version = "3.7.9"
            files = {
                "SKILL.md": (
                    f"---\nname: {name}\ndescription: Small workflow\nmetadata:\n"
                    f'  version: "{version}"\n---\nExample body\n'
                ).encode(),
                OPERATIONS: b"Generic operations",
                "references/sample.md": b"Keep this file",
            }
            if maintenance and name == "rqalpha-strategy":
                files["references/bundle.md"] = b"External bundle installation"
                files["SKILL.md"] += (
                    b"\nReview artifacts or `backtest show`.\nSee [maintenance](references/bundle.md). Refresh automatically.\n"
                )
            manifest["skills"][name] = {
                "path": f"skills/{name}",
                "version": version,
                "files": {relative: digest(raw) for relative, raw in files.items()},
            }
            if corrupt:
                files["references/sample.md"] = b"Changed"
            for relative, raw in files.items():
                archive.writestr(f"skills/{name}/{relative}", raw)
        archive.writestr("manifest.json", json.dumps(manifest))
    return digest(path.read_bytes())


def test_host_import_selects_workflows_and_adapts_operations(tmp_path: Path) -> None:
    archive = tmp_path / "collection.zip"
    target = tmp_path / "output"
    expected = sample_archive(archive)
    record = stage(target, archive, expected)
    assert record["sha256"] == expected
    assert record["version"] == "8.2.1"
    assert {p.name for p in target.iterdir()} == set(IMPORTED)
    for name in IMPORTED:
        assert record["skills"][name]["version"] == "3.7.9"
        assert (target / name / OPERATIONS).read_bytes() == (MAPPINGS / f"{name}.md").read_bytes()
        assert (target / name / "references/sample.md").read_bytes() == b"Keep this file"
        assert (target / name / "SKILL.md").read_text().endswith('\nversion: "3.7.9"\n---\nExample body\n')


def test_import_rejects_undeclared_or_corrupt_input(tmp_path: Path) -> None:
    archive = tmp_path / "collection.zip"
    expected = sample_archive(archive, corrupt=True)
    with pytest.raises(ValueError, match="digest"):
        read_archive(archive, "0" * 64)
    with pytest.raises(ValueError, match="manifest"):
        read_archive(archive, expected)
    expected = sample_archive(archive, omitted=IMPORTED[0])
    with pytest.raises(ValueError, match="Unsupported"):
        read_archive(archive, expected)
    with pytest.raises(ValueError, match="frontmatter"):
        promote_version(b'---\nname: sample\nmetadata:\n  version: "1.2.3"\n---\nBody\n', "sample", "1.2.4")


@pytest.mark.parametrize("name", ["../outside", "/absolute", "a/../../escape", "C:/unsafe", "link"])
def test_archive_rejects_unsafe_members_before_extraction(tmp_path: Path, name: str) -> None:
    archive = tmp_path / "unsafe.zip"
    with ZipFile(archive, "w") as output:
        entry = ZipInfo(name)
        if name == "link":
            entry.external_attr = (stat.S_IFLNK | 0o777) << 16
        output.writestr(entry, b"outside")
    with pytest.raises(ValueError, match="Unsafe"):
        read_archive(archive, digest(archive.read_bytes()))


def test_harness_mapping_keeps_native_data_provisioning_outside_the_agent(tmp_path: Path) -> None:
    archive = tmp_path / "collection.zip"
    target = tmp_path / "output"
    expected = sample_archive(archive, maintenance=True)
    record = stage(target, archive, expected)
    guide = (target / "rqalpha-strategy/SKILL.md").read_text()
    assert "references/bundle.md" not in record["skills"]["rqalpha-strategy"]["files"]
    assert "Refresh automatically" not in guide and "references/bundle.md" not in guide
    assert "Example body" in guide and "`backtest show`" not in guide and "`get_backtest`" in guide
    assert "engine_runtime" in (target / "rqalpha-strategy" / OPERATIONS).read_text()
    terms = (target / "investorch-portfolio" / OPERATIONS).read_text().splitlines()
    transfer = next(line for line in terms if line.startswith("| `transfer_portfolio_position`"))
    assert "`quantity`" in transfer and "transferred_cost" not in transfer


def test_bound_host_loads_reviewed_workflows_and_registered_task_tools(tmp_path):
    from agents import ModelSettings
    from agents.testing import ScriptedModel

    from investorch_harness.agents import create_agent
    from investorch_harness.application.skills import SkillOperations
    from tests.support.config import make_test_config

    config = make_test_config(tmp_path)
    skills = SkillOperations(config=config)
    tools = {tool.name for tool in create_agent(ScriptedModel(), ModelSettings(), config).tools}
    reviewed = json.loads(LOCK.read_text())["skills"]
    assert sorted(entry["name"] for entry in skills.enabled_catalog()) == sorted(reviewed)
    loaded = {name: skills.load(name) for name in reviewed}
    for name, metadata in reviewed.items():
        skill = loaded[name]
        assert skill["version"] == metadata["version"], name
        assert hashlib.sha256(skill["content"].encode()).hexdigest() == metadata["files"]["SKILL.md"], name
        assert sorted(skill["resources"]) == sorted(metadata["files"].keys() - {"SKILL.md"}), name
    guide = skills.inspect_content("rqalpha-strategy", OPERATIONS)["content"]
    for name in ("run_backtest", "get_backtest", "cancel_backtest", "get_core_status"):
        assert name in tools and f"`{name}`" in guide
    assert "detach=true" in guide and "run_id" in guide
    assert "backtest show" not in loaded["rqalpha-strategy"]["content"]
    assert "get_core_status" not in loaded["qmt-strategy"]["content"]
