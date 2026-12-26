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
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def verify_layout(dist: Path) -> tuple[Path, Path]:
    """Compare all runtime files between the wheel and sdist before installation."""
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    package = f"investorch_harness-{version}"
    wheel = dist / f"{package}-py3-none-any.whl"
    source = dist / f"{package}.tar.gz"
    prefix = f"{package}/src/"
    with zipfile.ZipFile(wheel) as binary, tarfile.open(source, "r:gz") as archive:
        wheel_files = {
            entry.filename: binary.read(entry)
            for entry in binary.infolist()
            if not entry.is_dir() and entry.filename.startswith("investorch_harness/")
        }
        source_files = {}
        for entry in archive:
            if entry.isdir():
                continue
            if not entry.isfile() or not entry.name.startswith(f"{package}/"):
                raise ValueError(f"Unexpected source distribution entry {entry.name}")
            relative = entry.name.removeprefix(f"{package}/")
            if relative.startswith("src/investorch_harness/"):
                source_files[entry.name.removeprefix(prefix)] = archive.extractfile(entry).read()
            elif relative not in {
                "PKG-INFO",
                "pyproject.toml",
                "pyproject.toml.orig",
                "LICENSE",
                "NOTICE",
                "README.md",
                "THIRD_PARTY_NOTICES.md",
            }:
                raise ValueError(f"Unexpected source distribution entry {relative}")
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
