"""Check bundled Skills or import selected workflows from a reviewed archive."""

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
LOCK = ROOT / "vendor/skills.lock.json"
IMPORTED = ("investorch-portfolio", "qmt-strategy", "rqalpha-strategy")
LOCAL = ("investorch-configuration", "skill-creator", "skill-installer")
OPERATIONS = "references/operations.md"
BUNDLE_GUIDE = "references/bundle.md"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_archive(path: Path, expected: str) -> tuple[dict, dict[str, bytes]]:
    """Check archive safety and verify only the host-selected files before writing."""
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
        manifest.get("format_version") != 1
        or not SEMVER.fullmatch(manifest.get("version", ""))
        or not set(IMPORTED).issubset(manifest.get("skills", {}))
    ):
        raise ValueError("Unsupported investment Skill collection")
    for name in IMPORTED:
        entry = manifest["skills"][name]
        prefix = f"skills/{name}/"
        if entry["path"] != prefix[:-1] or not SEMVER.fullmatch(entry["version"]):
            raise ValueError(f"Invalid manifest entry for {name}")
        actual = {path.removeprefix(prefix): digest(raw) for path, raw in files.items() if path.startswith(prefix)}
        if "SKILL.md" not in actual or actual != entry["files"]:
            raise ValueError(f"Archive contents do not match the Skill manifest for {name}")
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


def research_guide(content: bytes) -> bytes:
    """Keep data provisioning outside the Harness tool workflow."""
    lines = content.decode("utf-8").splitlines(keepends=True)
    descriptions = [i for i, line in enumerate(lines) if line.startswith("description: ")]
    if len(descriptions) != 1:
        raise ValueError("Review changed RQAlpha description before import")
    lines[descriptions[0]] = (
        "description: Write, submit, track or review daily RQAlpha strategies using InvestOrch Harness. "
        "Use for signal timing, momentum studies, coverage, fees, fills and result verification.\n"
    )
    links = [i for i, line in enumerate(lines) if f"({BUNDLE_GUIDE})" in line]
    if len(links) != 1:
        raise ValueError("Review changed RQAlpha data provisioning instructions before import")
    lines[links[0]] = (
        "Report missing coverage through the available tools. Leave market data provisioning to the operator.\n"
    )
    text = "".join(lines)
    if text.count("or `backtest show`") != 1:
        raise ValueError("Review changed RQAlpha result retrieval instructions before import")
    return text.replace("or `backtest show`", "or use `get_backtest` with action `show`").encode()


def inventory(directory: Path) -> dict:
    validated = validate_skill(directory, source_type="builtin")
    return {
        "version": validated.metadata.version,
        "files": {name: digest((directory / name).read_bytes()) for name in validated.files},
    }


def stage(target: Path, archive: Path, expected: str) -> dict:
    manifest, files = read_archive(archive, expected)
    outputs = {name: inventory(BUNDLED / name) for name in LOCAL}
    for name in IMPORTED:
        entry = manifest["skills"][name]
        if OPERATIONS not in entry["files"]:
            raise ValueError(f"Missing operation mapping for {name}")
        research = name == "rqalpha-strategy" and BUNDLE_GUIDE in entry["files"]
        for relative in entry["files"]:
            if research and relative == BUNDLE_GUIDE:
                continue
            content = files[f"skills/{name}/{relative}"]
            if relative == "SKILL.md":
                content = promote_version(content, name, entry["version"])
                if research:
                    content = research_guide(content)
            elif relative == OPERATIONS:
                content = (MAPPINGS / f"{name}.md").read_bytes()
            destination = target / name / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
        outputs[name] = inventory(target / name)
    return {
        "source": archive.name,
        "sha256": expected,
        "version": manifest["version"],
        "skills": outputs,
    }


def check_builtins(lock: dict) -> None:
    names = {*LOCAL, *IMPORTED}
    if set(lock["skills"]) != names or {p.name for p in BUNDLED.iterdir()} != names:
        raise ValueError("Unexpected bundled Skill inventory")
    for name in names:
        if inventory(BUNDLED / name) != lock["skills"][name]:
            raise ValueError(f"Unexpected changes to bundled Skill {name}")
    for name in IMPORTED:
        if (BUNDLED / name / OPERATIONS).read_bytes() != (MAPPINGS / f"{name}.md").read_bytes():
            raise ValueError(f"Stale host operation mapping for {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Reviewed source archive to reproduce or import")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Verify the bundled files and host operation mappings")
    mode.add_argument("--refresh", metavar="SHA256", help="Import a reviewed archive with this digest")
    args = parser.parse_args()
    if args.refresh is not None and args.archive is None:
        parser.error("--refresh requires --archive")
    lock = json.loads(LOCK.read_text())
    if args.archive is not None:
        expected = args.refresh if args.refresh is not None else lock["sha256"]
        with tempfile.TemporaryDirectory() as scratch:
            target = Path(scratch)
            result = stage(target, args.archive, expected)
            if args.refresh is not None:
                for name in IMPORTED:
                    existing = BUNDLED / name
                    if existing.exists():
                        shutil.rmtree(existing)
                    shutil.copytree(target / name, existing)
                LOCK.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
                lock = result
            elif result != lock:
                raise ValueError("Rebuilt Skills differ from the lock file")
    check_builtins(lock)
    print(f"Verified {len(lock['skills'])} built-ins.")


if __name__ == "__main__":
    main()
