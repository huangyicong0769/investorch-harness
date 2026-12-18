"""Stage one verified Core wheel for a locked Harness development environment."""

from __future__ import annotations

import argparse
import hashlib
import json
import tomllib
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def core_requirement() -> tuple[str, str]:
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    (package,) = [item for item in lock["package"] if item["name"] == "investorch"]
    (wheel,) = package["wheels"]
    version = package["version"]
    name = f"investorch-{version}-py3-none-any.whl"
    if package["source"] != {"registry": "wheelhouse"} or wheel.get("path") != name:
        raise ValueError("Expected a single portable Core wheel in the local registry")
    return name, version


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--wheel", type=Path, help="Explicit candidate from the reviewed Core build")
    source.add_argument("--pypi", action="store_true", help="Use the matching official version and checksum from PyPI")
    parser.add_argument(
        "--sha256", help="Required for a local candidate, optional additional pin for the official release"
    )
    options = parser.parse_args()
    name, version = core_requirement()
    if options.wheel:
        if options.wheel.name != name or not options.sha256:
            parser.error(f"Supply {name} and its --sha256 from the Core build")
        payload = options.wheel.read_bytes()
        expected = options.sha256
    else:
        with urlopen(f"https://pypi.org/pypi/investorch/{version}/json", timeout=30) as response:
            release = json.load(response)
        (wheel,) = [item for item in release["urls"] if item["filename"] == name and not item["yanked"]]
        address = urlsplit(wheel["url"])
        if address.scheme != "https" or address.hostname != "files.pythonhosted.org":
            parser.error("The Core download must come from the official Python package repository")
        expected = wheel["digests"]["sha256"]
        if options.sha256 and options.sha256 != expected:
            parser.error("The official Core wheel does not match the additional pin")
        with urlopen(wheel["url"], timeout=60) as response:
            payload = response.read()
    if hashlib.sha256(payload).hexdigest() != expected:
        parser.error("Core SHA-256 mismatch")
    destination = ROOT / "wheelhouse" / name
    destination.parent.mkdir(exist_ok=True)
    destination.write_bytes(payload)
    print(f"{expected}  wheelhouse/{name}")


if __name__ == "__main__":
    main()
