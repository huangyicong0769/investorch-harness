# Prepare a Harness release

## Validate the client

Install the dependencies declared in `pyproject.toml`. For an unpublished compatible dependency, set `UV_FIND_LINKS` to an absolute directory containing the verified wheel before running these commands. In a clean checkout, `uv sync` creates a local environment and lock. Keep that resolution for the rest of the run.

```bash
uv sync --dev
uv run --locked python scripts/bundle_skills.py --check
uv run --locked python scripts/check_release.py --tag v0.2.0
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest
uv run --locked python scripts/qualify_management_storage.py
```

The release checker compares the proposed tag with the Python and frontend metadata and checks the release notes. The storage rehearsal uses synthetic data.

## Update the built-in workflows

Routine checks use the client files and [inventory](../vendor/skills.lock.json). To import a new release, obtain the archive and its SHA-256 digest from a trusted source. Review the license, workflow changes and operation mappings. Set `SKILLS_ZIP` to the archive path and `SKILLS_SHA256` to the reviewed digest.

```bash
uv run --locked python scripts/bundle_skills.py --archive "$SKILLS_ZIP" --refresh "$SKILLS_SHA256"
uv run --locked python scripts/bundle_skills.py --archive "$SKILLS_ZIP" --check
git diff -- src/investorch_harness/resources/skills vendor/skills.lock.json
```

Commit the generated client resources and inventory. Keep the input archive outside the repository. Existing installations pick up changes with `investorch-agent --update`.

## Build and inspect

Use the Node version in `frontend/.node-version`. Build from a clean checkout with an empty distribution directory.

```bash
(cd frontend && npm ci && npm run typecheck && npm run lint && npm run build && npm run licenses:check)
git diff --exit-code -- src/investorch_harness/web/static
uv build --no-sources
uv run --no-project --with packaging --python 3.12 python scripts/smoke_distributions.py --python 3.12
uv run --no-project --with packaging --python 3.12 python scripts/smoke_distributions.py --python 3.13
uv run --no-project --with packaging --python 3.12 python scripts/smoke_distributions.py --python 3.14
```

To exercise a specific unpublished Core wheel, append `--core-wheel "$CORE_WHEEL"` to each smoke command. The script records its SHA-256 and installs that exact wheel alongside each Harness format.

The smoke script compares the client runtime files, checks the client entry point and starts production Web Setup without inference in independent installations. It writes `dist/SHA256SUMS`. On macOS, exercise native terminal clients with `uv run --locked python scripts/qualify_release_runtime.py --evidence-dir "$PRIVATE_EVIDENCE"`. Keep terminal captures and instance files private.

Publish only the reviewed wheel, source distribution, checksums and release notes. Verify the downloads against the recorded digests and repeat a clean install.
