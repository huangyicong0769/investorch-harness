# Prepare a Harness release

This project has no inherited publisher, deployment environment or automatic upload step. CI uses read-only repository permissions. Its package matrix checks Python 3.12, 3.13 and 3.14. The experimental first release uses a separately reviewed GitHub wheel and sdist.

## Candidate inputs

1. Record the exact Harness commit, reviewed Core wheel digest and Skills archive digest. Keep the wheel outside source control. Match the Skills archive against `vendor/skills.lock.json`. The first release order is Core, Skills, then Harness.
2. For a local Core candidate, export `CORE_WHEEL` and `CORE_SHA256` from the reviewed build records and run the following commands. When Core has been published, use `uv run --no-project --python 3.12 python scripts/prepare_core.py --pypi` instead. CI uses that official source. Before publication the checks must be run locally with the supplied candidate.
3. The editable lock uses `wheelhouse/` only for the Core wheel. The installed project declares `investorch>=0.4.0,<0.5` and contains no checkout references. Reinstall the package when replacing an unpublished wheel at the same version.

```bash
uv run --no-project --python 3.12 python scripts/prepare_core.py \
  --wheel "$CORE_WHEEL" --sha256 "$CORE_SHA256"
uv sync --locked --dev --reinstall-package investorch
uv run --locked python scripts/bundle_skills.py --check
uv run --locked python scripts/check_release.py --tag v0.1.0
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest
uv run --locked python scripts/qualify_management_storage.py
```

The release checker validates a proposed version string without creating a tag. To advance Skills, review a fixed archive and its notices, update its version and filename in `scripts/bundle_skills.py`, and place it in `vendor/`. Run `uv run --locked python scripts/bundle_skills.py --refresh "$SKILLS_SHA256"`. Inspect the generated diff and rerun `--check`. Never use that maintainer command against an installed workspace.

## Build and inspect

Use the Node version in `frontend/.node-version`. Build from a clean checkout with an empty distribution directory.

```bash
(cd frontend && npm ci && npm run typecheck && npm run lint && npm run build && npm run licenses:check)
git diff --exit-code -- src/investorch_harness/web/static
uv build --no-sources
uv run --no-project --python 3.12 python scripts/smoke_distributions.py --python 3.12
uv run --no-project --python 3.12 python scripts/smoke_distributions.py --python 3.13
uv run --no-project --python 3.12 python scripts/smoke_distributions.py --python 3.14
```

The smoke script compares runtime files, checks both package records and console scripts, installs each format in an independent environment, runs production Web Setup without inference and writes `dist/SHA256SUMS`. Check that no user data, external wheel, old business module or publisher configuration appears. Run `uv run --locked python scripts/qualify_release_runtime.py --evidence-dir "$PRIVATE_EVIDENCE"` on macOS to exercise native PTY clients. The optional real-provider scripts require separate credentials and authorization.

## Review and publication

Keep candidates local and identify them by commit and digest. Review the diff, bilingual notes, ownership mapping, migration and rollback evidence before opening a PR or creating a repository. After the owner has separately authorized publication, verify the target repository, branch rules and source commit. Use only the reviewed archives and checksums. Check public downloads against the recorded digests and repeat a clean install. Never upload the evidence directory or local instance files.
