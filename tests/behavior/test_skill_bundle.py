"""Reproduce the bundled Skills and exercise the pinned, offline QMT example."""

import json
import stat
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import pytest

from scripts.bundle_skills import (
    ARCHIVE,
    BUNDLED,
    IMPORTED,
    LOCK,
    OPERATIONS,
    digest,
    inventory,
    promote_version,
    read_archive,
    stage,
)


def test_rebuild_changes_only_version_and_operations(tmp_path: Path) -> None:
    lock = json.loads(LOCK.read_text())
    manifest, files = read_archive(ARCHIVE, lock["sha256"])
    assert stage(tmp_path, lock["sha256"]) == lock
    assert not (BUNDLED / "investorch").exists()
    for name in IMPORTED:
        directory = BUNDLED / name
        assert inventory(directory) == lock["skills"][name]
        for relative in manifest["skills"][name]["files"]:
            source = files[f"skills/{name}/{relative}"]
            actual = (directory / relative).read_bytes()
            if relative == OPERATIONS:
                assert (
                    source != actual and b"investorch portfolio" not in actual and b"investorch backtest" not in actual
                )
            elif relative == "SKILL.md":
                assert actual.split(b"\n---\n", 1)[1] == source.split(b"\n---\n", 1)[1]
            else:
                assert actual == source


def test_pinned_archive_and_declared_version_are_mandatory() -> None:
    with pytest.raises(ValueError, match="digest"):
        read_archive(ARCHIVE, "0" * 64)
    with pytest.raises(ValueError, match="frontmatter"):
        promote_version(b'---\nname: sample\nmetadata:\n  version: "0.1.0"\n---\nBody\n', "sample", "0.1.1")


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


def test_bundled_observation_example_uses_mock_callbacks(tmp_path: Path) -> None:
    check = BUNDLED / "qmt-strategy/scripts/check_observation.py"
    result = subprocess.run(
        [sys.executable, "-I", str(check)], cwd=tmp_path, text=True, capture_output=True, timeout=30, check=True
    )
    assert json.loads(result.stdout) == {
        "syntax": "pass",
        "pure_math_cases": 8,
        "simulated_callbacks": 5,
        "qmt_runtime": "not_executed",
    }
