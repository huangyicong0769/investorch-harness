"""Rebuild the host's three investment Skills from a reviewed, pinned archive."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import stat
import tempfile
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

import yaml

from investorch_harness.skills.validation import MAX_FILE_BYTES, MAX_FILES, MAX_TOTAL_BYTES, SEMVER, validate_skill

ROOT = Path(__file__).resolve().parents[1]
BUNDLED = ROOT / "src/investorch_harness/resources/skills"
MAPPINGS = ROOT / "scripts/skill-overrides"
ARCHIVE = ROOT / "vendor/investorch-skills-0.1.0.zip"
LOCK = ROOT / "vendor/skills.lock.json"
IMPORTED = ("investorch-portfolio", "qmt-strategy", "rqalpha-strategy")
LOCAL = ("investorch-configuration", "skill-creator", "skill-installer")
OPERATIONS = "references/operations.md"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_archive(path: Path, expected: str) -> tuple[dict, dict[str, bytes]]:
    """Check the archive and each declared member before writing a single file."""
    if digest(path.read_bytes()) != expected:
        raise ValueError("Skill archive differs from the reviewed digest")
    files: dict[str, bytes] = {}
    with ZipFile(path) as package:
        entries = package.infolist()
        if len(entries) > MAX_FILES or sum(info.file_size for info in entries) > MAX_TOTAL_BYTES:
            raise ValueError("Skill archive exceeds the size or file count limit")
        for info in entries:
            name = info.filename
            member = PurePosixPath(name)
            if (
                not member.parts
                or member.is_absolute()
                or ".." in member.parts
                or "\\" in name
                or ":" in name
                or name != member.as_posix()
                or name in files
                or info.file_size > MAX_FILE_BYTES
                or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG)
            ):
                raise ValueError(f"Unsafe or duplicate archive member {name!r}")
            files[name] = package.read(info)
    manifest = json.loads(files.pop("manifest.json"))
    if (
        manifest["format_version"] != 1
        or manifest["version"] != "0.1.0"
        or manifest["core"] != ">=0.4.0,<0.5"
        or manifest["cli_schema_version"] != 1
        or set(manifest["skills"]) != {*IMPORTED, "investorch"}
    ):
        raise ValueError("Unsupported investment Skill collection")
    declared = dict(manifest["resources"])
    for name, entry in manifest["skills"].items():
        if entry["path"] != f"skills/{name}" or not SEMVER.fullmatch(entry["version"]):
            raise ValueError(f"Invalid manifest entry for {name}")
        for relative, checksum in entry["files"].items():
            identity = f"skills/{name}/{relative}"
            if identity in declared:
                raise ValueError(f"Duplicate manifest entry for {identity}")
            declared[identity] = checksum
    if declared != {name: digest(raw) for name, raw in files.items()}:
        raise ValueError("Archive contents do not match the Skill manifest")
    return manifest, files


def promote_version(content: bytes, name: str, version: str) -> bytes:
    """Expose metadata.version to the original host without modifying the body."""
    lines = content.decode("utf-8").splitlines(keepends=True)
    end = lines.index("---\n", 1)
    metadata = yaml.safe_load("".join(lines[1:end]))
    if (
        lines[0] != "---\n"
        or metadata["name"] != name
        or metadata["metadata"]["version"] != version
        or "version" in metadata
    ):
        raise ValueError(f"Unexpected frontmatter for {name}")
    lines.insert(end, f'version: "{version}"\n')
    return "".join(lines).encode()


def inventory(directory: Path) -> dict:
    validated = validate_skill(directory, source_type="builtin")
    return {
        "version": validated.metadata.version,
        "files": {name: digest((directory / name).read_bytes()) for name in validated.files},
    }


def stage(target: Path, expected: str) -> dict:
    manifest, files = read_archive(ARCHIVE, expected)
    outputs = {name: inventory(BUNDLED / name) for name in LOCAL}
    for name in IMPORTED:
        entry = manifest["skills"][name]
        if OPERATIONS not in entry["files"]:
            raise ValueError(f"Missing operation mapping for {name}")
        for relative in entry["files"]:
            content = files[f"skills/{name}/{relative}"]
            if relative == "SKILL.md":
                content = promote_version(content, name, entry["version"])
            elif relative == OPERATIONS:
                content = (MAPPINGS / f"{name}.md").read_bytes()
            destination = target / name / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
        outputs[name] = inventory(target / name)
    return {
        "source": ARCHIVE.name,
        "sha256": expected,
        "version": manifest["version"],
        "core": manifest["core"],
        "skills": outputs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--check", action="store_true", help="Regenerate in a temporary directory and check the packaged files"
    )
    mode.add_argument(
        "--refresh", metavar="SHA256", help="Refresh the source tree from a reviewed archive with this digest"
    )
    args = parser.parse_args()
    expected = args.refresh or json.loads(LOCK.read_text())["sha256"]
    with tempfile.TemporaryDirectory() as scratch:
        target = Path(scratch)
        result = stage(target, expected)
        text = json.dumps(result, sort_keys=True, indent=2) + "\n"
        if args.refresh:
            for name in IMPORTED:
                existing = BUNDLED / name
                if existing.exists():
                    shutil.rmtree(existing)
                shutil.copytree(target / name, existing)
            LOCK.write_text(text)
        if text != LOCK.read_text() or set(p.name for p in BUNDLED.iterdir()) != set(result["skills"]):
            raise SystemExit("Unexpected bundled Skill inventory or stale lock file")
        for name, record in result["skills"].items():
            if inventory(BUNDLED / name) != record:
                raise SystemExit(f"Unexpected changes to generated Skill {name}")
    print(f"Verified {ARCHIVE.name} ({expected}) and six built-ins.")


if __name__ == "__main__":
    main()
