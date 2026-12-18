# End-to-end checks

Prepare the verified Core wheel as described in [the development guide](../README.md), then run `uv run --locked pytest`. The test suite uses isolated roots, real SQLite databases and controlled model connections. The synthetic market study runs the reviewed example from the pinned Skill collection. Do not substitute private strategy files, market data or account credentials.

The 0.3.3 baseline has 151 test IDs. Harness keeps 148 IDs. The three tests in `test_portfolio_migration_cli_behavior.py` and their SQL fixtures moved to Core. `test_skill_cli_behavior.py` covers the explicit binding requirement, including refusal before adoption. `test_web_management_behavior.py` distinguishes new Core-only Setup, explicit adoption of a configuration-only root and recovery after lost databases.

Use `scripts/qualify_management_storage.py` for the full backup and restoration rehearsal. `scripts/smoke_distributions.py` runs outside the checkout. See [the release checklist](../docs/Publishing.md).
