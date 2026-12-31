# InvestOrch Harness

[简体中文](README.zh-CN.md)

InvestOrch Harness 0.2.0 is the experimental Web, Textual and plain-console client for InvestOrch Core `>=0.5.0,<0.6`. It keeps the original Agent runtime, Session history, approvals and six managed Skills. Core owns the Portfolio Ledger, business settings and backtest artifacts. Both packages use the same local instance.

On an existing bound host, review local edits, run `investorch-agent --update` to refresh managed Skills and restart. See [0.2.0 changes](docs/releases/0.2.0.md).

**Upgrading from the combined 0.3.3 package?** Stop all writers and follow the [upgrade rehearsal](docs/Upgrade.md) on a private copy first. Starting the new client on an unadopted instance displays recovery guidance. The old `investorch` command now opens Core help. Start this client with `investorch-agent`.

## Try the candidate

Use macOS or Linux with [uv](https://docs.astral.sh/uv/) and Python 3.12–3.14. The command execution tool currently requires macOS. Node is only needed to develop the frontend.

In an empty directory, place both reviewed wheels and verify their SHA-256 digests against the supplied build records. The following commands use an isolated interpreter and disposable home.

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python \
  ./investorch-*.whl \
  ./investorch_harness-0.2.0-py3-none-any.whl
export HOME="$(mktemp -d)"
.venv/bin/investorch-agent web --port 1334
```

Open [the local Setup page](http://127.0.0.1:1334/setup). Web listens on loopback. Setup supports a Responses-compatible API connection or eligible ChatGPT authorization. Choose the models for the required roles. Optional connection tests send a real request. Local conversations, files and credentials may be shared with the configured providers or MCP services as needed for their calls.

In the same activated environment, `investorch-agent` opens the TUI and `investorch-agent --plain` opens the diagnostic console. `investorch-agent doctor` checks the complete instance without starting models. `investorch doctor` checks Core alone.

## Select a Core instance

Use `--root DIR` to open the same instance as Core. Set `DIR` to the **absolute path of the instance directory** containing `core.toml`. Its configured Workspace and State directories stay in place. Supply the option once, before the command or after the relevant subcommand. Omitting the option selects `~/.investorch`. Both paths can be symbolic links. Each command selects its own root. A diagnostic check leaves the instance unbound.

```bash
investorch-agent doctor --root "$DIR" --json
investorch-agent web --root "$DIR" --port 1334
```

After stopping Web, use `investorch-agent --root "$DIR"` for TUI or `investorch-agent --plain --root "$DIR"` for the console. Stop the client before running `investorch-agent --update --root "$DIR"`. Use `investorch-agent upgrade check --root "$DIR" --json` for a full offline preflight.

## Shared service

The first business request starts a persistent local Core Service for this Root. Other Shells, clients and Sessions reuse it. A client from a different Core version must wait for a coordinated restart. Verify the interpreter and queue with `investorch service status --root "$DIR" --json`. Use `investorch doctor` for Worker configuration and observed versions. Keep the service environment installed until that service has stopped.

For an approved long simulation, use the Agent tool `run_backtest` with `detach=true`. Save the Root and `run_id`. Use `get_backtest` to list tasks, check status, wait or inspect a saved result. A disconnected client, a cleared Session or a timed-out wait leaves the task running. Only `cancel_backtest` requests cancellation, subject to approval. Before an [offline backup](docs/Backup_and_Recovery.md), close the clients and stop the service after draining its queue.

## Use the released wheel

After Core and Harness are released, install Core and the reviewed Harness wheel as separate tools. A private dependency in a tool environment does not put its command on your shell path.

```bash
uv tool install --python 3.12 'investorch>=0.5.0,<0.6'
uv tool install --python 3.12 ./investorch_harness-0.2.0-py3-none-any.whl
investorch-agent web
```

The first release is prepared for GitHub distribution. The client has no inherited PyPI publishing identity. `uv tool uninstall investorch-harness` removes a tool installation and leaves separately installed Core and user files in place.

## What stays local

- The default root is `~/.investorch`. Fresh Setup initializes an empty root or binds to a healthy Core instance. Missing databases in an existing installation require recovery.
- `core.toml` controls shared paths, backtests, Ledger limits and the CNEquity configuration path. `investorch.toml` controls models, credentials, approvals and host preferences. Save changes for each owner separately. A pending restart keeps the active data source intact.
- `investorch-agent --update` refreshes managed built-ins on a bound host. Review local changes first and restart afterwards. Custom Skills, forks, enabled flags, Memory and stored Session prompts are retained.
- Web supports Portfolio summaries, Ledger history and questions about a selected Portfolio. Writes and strategy execution follow the host approval policy. A backtest runs Python with the user's permissions. Review the strategy first. A confirmed trade in a Ledger sends no order.
- Reconcile the Ledger after an uncertain write and check both sides of each transfer. Submission captures the entry file and Core settings. Keep imports, data and dependencies stable until completion.

## Develop and verify

`uv sync` resolves the declared dependency ranges and writes a local `uv.lock`. To use an unpublished Core, set `UV_FIND_LINKS` to the absolute directory containing the verified wheel. The tests use installed Python dependencies and the resources in this repository.

```bash
uv sync --dev
uv run --locked python scripts/bundle_skills.py --check
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked pytest
uv run --locked python scripts/qualify_management_storage.py
uv build --no-sources
uv run --no-project --with packaging --python 3.12 python scripts/smoke_distributions.py
```

For Web changes use `frontend/.node-version` and run `npm ci`, `npm run typecheck`, `npm run lint`, `npm run build` and `npm run licenses:check` from `frontend/`. Commit the generated client under `src/investorch_harness/web/static/`.

## Further reading

[Configuration](docs/Configuration.md) · [Backup and recovery](docs/Backup_and_Recovery.md) · [Architecture](docs/InvestOrch_Agent_Architecture.md) · [Session runtime](docs/Runtime_Session_Execution_Model.md) · [Maintenance](docs/InvestOrch_Agent_Product_Roadmap.md) · [Release checklist](docs/Publishing.md) · [Source provenance](ORIGIN.md) · [MITNC-1.1 license](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)

Research results and simulations are for review. Market data and model output can be incomplete. Verify them before making investment decisions.
