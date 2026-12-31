"""Exercise distribution checks against temporary project, wheel and sdist metadata."""

import io
import json
import tarfile
import zipfile
from pathlib import Path

import pytest

from scripts import smoke_distributions

CORE = "investorch>=7.2,<8"
SUPPORT = "sample-lib[crypto]>=1; python_version >= '3.12'"
DECLARED = (CORE, SUPPORT)


def write_packages(tmp_path: Path, monkeypatch, *, wheel=DECLARED, sdist=DECLARED, build=DECLARED, project=DECLARED):
    """Use synthetic project versions so an independent release does not change these cases."""
    monkeypatch.setattr(smoke_distributions, "ROOT", tmp_path)
    version = "9.8.7"

    def project_toml(requirements):
        return f'[project]\nversion = "{version}"\ndependencies = {json.dumps(requirements)}\n'.encode()

    (tmp_path / "pyproject.toml").write_bytes(project_toml(project))
    stem = f"investorch_harness-{version}"
    binary = tmp_path / f"{stem}-py3-none-any.whl"
    source = tmp_path / f"{stem}.tar.gz"
    module = "investorch_harness/__init__.py"

    def headers(requirements):
        return "".join(f"Requires-Dist: {item}\n" for item in requirements).encode()

    with zipfile.ZipFile(binary, "w") as archive:
        archive.writestr(module, b"")
        archive.writestr(f"{stem}.dist-info/METADATA", headers(wheel))
    with tarfile.open(source, "w:gz") as archive:
        for relative, content in (
            ("PKG-INFO", headers(sdist)),
            ("pyproject.toml", project_toml(build)),
            (f"src/{module}", b""),
        ):
            entry = tarfile.TarInfo(f"{stem}/{relative}")
            entry.size = len(content)
            archive.addfile(entry, io.BytesIO(content))
    return binary, source


def test_distribution_dependencies_accept_equivalent_spellings(tmp_path, monkeypatch):
    equivalent = ('Sample_Lib[crypto] >= 1 ; python_version >= "3.12"', "InvestOrch <8, >=7.2")
    packages = write_packages(tmp_path, monkeypatch, wheel=equivalent, sdist=equivalent, build=equivalent)
    assert smoke_distributions.verify_layout(tmp_path) == packages


@pytest.mark.parametrize("artifact", ["wheel", "sdist", "build"])
@pytest.mark.parametrize(
    "changed",
    [
        ("investorch", SUPPORT),
        (CORE, "sample-lib[crypto]>=1; python_version < '3.12'"),
        (CORE, "sample-lib>=1; python_version >= '3.12'"),
        (CORE,),
        (*DECLARED, "unexpected"),
        (*DECLARED, SUPPORT),
    ],
    ids=["range", "marker", "extra", "missing", "unexpected", "duplicate"],
)
def test_distribution_dependencies_reject_drift_in_either_archive(tmp_path, monkeypatch, artifact, changed):
    write_packages(tmp_path, monkeypatch, **{artifact: changed})
    with pytest.raises(ValueError, match=artifact):
        smoke_distributions.verify_layout(tmp_path)


@pytest.mark.parametrize(
    "dependencies",
    [
        (SUPPORT,),
        (*DECLARED, "rQAlpha-simulator"),
        (*DECLARED, "CNEQUITY"),
        (*DECLARED, "helper @ file:///tmp/helper"),
    ],
    ids=["missing-core", "engine", "cnequity", "direct"],
)
def test_distributions_must_respect_client_boundary_even_when_all_sources_agree(tmp_path, monkeypatch, dependencies):
    write_packages(
        tmp_path, monkeypatch, project=dependencies, wheel=dependencies, sdist=dependencies, build=dependencies
    )
    with pytest.raises(ValueError, match="Harness"):
        smoke_distributions.verify_layout(tmp_path)
