# Testing InvestOrch Harness

Follow the [development setup](../README.md#develop-and-verify) and run `uv run --locked pytest`. Tests use temporary instances, SQLite databases and controlled model responses. They exercise client behavior through the installed Python API. Backtest tool tests inject a service result to check approval, display and failure handling. Skill importer tests generate minimal archives in temporary directories.

`uv run --locked python scripts/bundle_skills.py --check` verifies the six built-ins and the client operation guides. `scripts/qualify_management_storage.py` exercises full backup, redaction and restoration. `scripts/smoke_distributions.py` installs the client outside the checkout and checks Setup and the `investorch-agent` entry point. See the [release checklist](../docs/Publishing.md).
