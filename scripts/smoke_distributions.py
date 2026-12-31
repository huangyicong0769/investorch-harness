"""Install and run both formats in independent environments outside the repository."""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import tarfile
import tempfile
import tomllib
import zipfile
from collections import Counter
from email.parser import BytesHeaderParser
from email.policy import default
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[1]


def metadata_dependencies(content: bytes) -> Counter[Requirement]:
    headers = BytesHeaderParser(policy=default).parsebytes(content)
    return Counter(Requirement(str(value)) for value in headers.get_all("Requires-Dist", []))


def verify_dependencies(kind: str, actual: Counter[Requirement], expected: Counter[Requirement]) -> None:
    if actual != expected:
        missing = sorted(map(str, (expected - actual).elements()))
        unexpected = sorted(map(str, (actual - expected).elements()))
        raise ValueError(f"{kind} dependencies differ from pyproject.toml: missing {missing}, unexpected {unexpected}")


def verify_layout(dist: Path) -> tuple[Path, Path]:
    """Check dependencies and compare all runtime files before installation."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    expected = Counter(Requirement(item) for item in project["dependencies"])
    names = {canonicalize_name(req.name) for req in expected}
    if "investorch" not in names:
        raise ValueError("Harness must declare a Core dependency")
    if any(name.startswith(("rqalpha", "cnequity")) for name in names) or any(req.url for req in expected):
        raise ValueError("Harness must not depend on engines or direct URLs")

    package = f"investorch_harness-{project['version']}"
    wheel = dist / f"{package}-py3-none-any.whl"
    source = dist / f"{package}.tar.gz"
    prefix = f"{package}/src/"
    with zipfile.ZipFile(wheel) as binary, tarfile.open(source, "r:gz") as archive:
        metadata = f"{package}.dist-info/METADATA"
        if binary.namelist().count(metadata) != 1:
            raise ValueError("Expected one wheel METADATA file")
        verify_dependencies("wheel METADATA", metadata_dependencies(binary.read(metadata)), expected)
        wheel_files = {
            entry.filename: binary.read(entry)
            for entry in binary.infolist()
            if not entry.is_dir() and entry.filename.startswith("investorch_harness/")
        }
        metadata_names = {"PKG-INFO", "pyproject.toml"}
        source_metadata = {}
        source_files = {}
        for entry in archive:
            if entry.isdir():
                continue
            if not entry.isfile() or not entry.name.startswith(f"{package}/"):
                raise ValueError(f"Unexpected source distribution entry {entry.name}")
            relative = entry.name.removeprefix(f"{package}/")
            if relative.startswith("src/investorch_harness/"):
                source_files[entry.name.removeprefix(prefix)] = archive.extractfile(entry).read()
            elif relative in metadata_names:
                if relative in source_metadata:
                    raise ValueError(f"Duplicate sdist {relative}")
                source_metadata[relative] = archive.extractfile(entry).read()
            elif relative not in {
                "pyproject.toml.orig",
                "LICENSE",
                "NOTICE",
                "README.md",
                "THIRD_PARTY_NOTICES.md",
            }:
                raise ValueError(f"Unexpected source distribution entry {relative}")
        if source_metadata.keys() != metadata_names:
            raise ValueError("Expected both sdist PKG-INFO and pyproject.toml")
        verify_dependencies("sdist PKG-INFO", metadata_dependencies(source_metadata["PKG-INFO"]), expected)
        build = tomllib.loads(source_metadata["pyproject.toml"].decode())["project"]
        verify_dependencies("sdist build", Counter(Requirement(item) for item in build["dependencies"]), expected)
        if not wheel_files or wheel_files != source_files:
            raise ValueError("The wheel and sdist have different runtime files")
        for filename in wheel_files:
            if filename.endswith((".pyc", ".db", ".sqlite", ".whl", ".zip", ".toml")) or filename.startswith(
                ("investorch_harness/portfolio/", "investorch_harness/backtest/")
            ):
                raise ValueError(f"Unexpected packaged file {filename}")
    return wheel, source


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--python", default=(ROOT / ".python-version").read_text().strip())
    parser.add_argument("--core-wheel", type=Path, help="Test an exact local Core candidate in both installations")
    options = parser.parse_args()
    candidate = []
    if options.core_wheel is not None:
        wheel = options.core_wheel.resolve(strict=True)
        if not wheel.match("investorch-*.whl"):
            parser.error("--core-wheel requires an investorch wheel")
        print(f"Core {hashlib.sha256(wheel.read_bytes()).hexdigest()}  {wheel.name}", flush=True)
        candidate = ["--with", str(wheel)]
    artifacts = verify_layout(options.dist.resolve())
    with tempfile.TemporaryDirectory(prefix="harness-qualification-") as temporary:
        base = Path(temporary).resolve()
        test = base / "package_smoke.py"
        shutil.copyfile(ROOT / "scripts/package_smoke.py", test)
        for kind, artifact in zip(("wheel", "sdist"), artifacts, strict=True):
            home = base / kind
            home.mkdir()
            env = os.environ.copy()
            for key in ("PYTHONPATH", "VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT"):
                env.pop(key, None)
            env["UV_CACHE_DIR"] = subprocess.check_output(["uv", "cache", "dir"], env=env, text=True).strip()
            env["UV_PYTHON_INSTALL_DIR"] = subprocess.check_output(["uv", "python", "dir"], env=env, text=True).strip()
            env["HOME"] = str(home)
            print(f"Qualifying {artifact.name}", flush=True)
            subprocess.run(
                [
                    "uv",
                    "run",
                    "--isolated",
                    "--no-project",
                    "--python",
                    options.python,
                    "--with",
                    str(artifact),
                    *candidate,
                    "python",
                    str(test),
                ],
                cwd=base,
                env=env,
                check=True,
            )

    checksums = "".join(f"{hashlib.sha256(file.read_bytes()).hexdigest()}  {file.name}\n" for file in artifacts)
    (options.dist / "SHA256SUMS").write_text(checksums)
    print(checksums, end="")


if __name__ == "__main__":
    main()
