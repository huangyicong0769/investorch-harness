# Upgrade an instance

[简体中文](Upgrade.zh-CN.md)

## From Harness 0.1.x and Core 0.4.x

1. Stop all legacy clients, scripts and direct writers. The new lock cannot enforce cooperation from older releases. Create and verify a full offline backup with the old tools. Check the Ledger, Sessions and past backtests on a private copy.
2. Install Core 0.5.x and Harness 0.2.0 together in an isolated environment. Check `investorch-agent --version`. Prepare the same Core version in any approved Worker environment. Run `investorch-agent doctor --root "$ROOT" --json` and apply only necessary offline migrations.
3. Preserve local edits and run `investorch-agent --update --root "$ROOT"` on a bound host. Check the service version and interpreter with `investorch service start --root "$ROOT"` and `investorch service status --root "$ROOT" --json`. Open Harness and compare positions, Session links, old reports and installed Skills.
4. On later upgrades, close clients, inspect the queue and use `investorch service stop --wait --root "$ROOT"` before taking the next backup and replacing packages. Before rollback, preserve the latest state and verify the older environment on its matching copy. Reconcile all newer entries and tasks before switching.

## Rehearse the split from 0.3.3

**Keep the 0.3.3 environment and an untouched full copy of its root.** Rehearse with a disposable copy first. Core and Harness must point to the same root and must never run alongside the old application against that copy.

| Combined 0.3.3 | Split installation |
| --- | --- |
| `investorch` | `investorch-agent` for TUI. Bare `investorch` displays Core help |
| `investorch web --port 1334` | `investorch-agent web --port 1334` |
| `investorch --plain` | `investorch-agent --plain` |
| `investorch --update` | `investorch-agent --update` after binding the host |
| `investorch migrate sessions` | `investorch-agent migrate sessions` |
| `investorch migrate portfolio` or `investorch data` | Keep these Core commands |
| `investorch doctor` and `investorch upgrade check` | Add `-agent` to inspect the complete instance |
| `investorch backup create` | Core files only. Use `investorch-agent backup create` for the full instance |

## 1. Freeze and record the source

Stop Web, terminal sessions, external writers, model jobs and background processes. Make a private offline copy of the entire original root, including sidecars, credentials, migration archives and custom directories. Preserve external dependencies and market data separately. Keep an independent copy for rollback. Record the original package versions and hashes. Check Portfolio IDs, latest Ledger sequences and balances, costs, bindings, runs, Session links, Journal files, disabled and custom Skills, and Memory.

Use absolute executable paths. `OLD` selects the original environment. `CORE` and `HOST` select the isolated candidate environment described in [the installation guide](../README.md). `TRIAL` is a private temporary user home containing the copy in `.investorch`. `OUT` is an existing empty directory outside the root. Work with synthetic credentials and no live integrations. Pass the same `--root "$COPY"` to every client command. With the split packages, `COPY` may also point to a private copy outside the temporary home.

```bash
COPY="$TRIAL/.investorch"
"$OLD" doctor --root "$COPY" --json
"$OLD" backup create --root "$COPY" --output "$OUT/before.zip"
"$OLD" backup verify "$OUT/before.zip"
"$CORE" backup verify "$OUT/before.zip"
```

Review all warnings. Diagnostic exit codes are 0 for healthy or disabled, 1 for warnings or unknown status and 2 for errors. An unknown WAL result is not a clean bill of health. Stop writers and inspect a consistent snapshot. Never create a replacement database to clear a warning.

## 2. Adopt the business configuration

```bash
"$CORE" migrate instance --root "$COPY" --dry-run --json
```

Confirm the detected data paths, schema, counts, bindings and exclusions. Resolve any missing database, ambiguity, live deployment or unsupported schema before proceeding. If the original TOML is missing, supply the confirmed `--workspace` and `--state` together. For a new directory containing only `investorch.toml` and no prior data, use `investorch init --from-config-only --root "$COPY"`. Use that exception only after establishing that no storage was lost.

```bash
"$CORE" migrate instance --root "$COPY" --json
"$CORE" migrate portfolio --root "$COPY" --dry-run
"$CORE" doctor --root "$COPY" --json
"$HOST" doctor --root "$COPY" --json
```

`core.toml` now owns business settings. The original `investorch.toml` remains available to Harness. Its old business overrides are ignored. Paths and databases stay in place. Schema v6 needs no economic rewrite. Follow the preview before explicitly running `investorch migrate portfolio` for earlier formats. Preserve any migration archive outside the working copy.

## 3. Bind and verify Harness

For pre-0.3.3 Session history use `"$HOST" migrate sessions --root "$COPY" --dry-run`, inspect the preview, then omit `--dry-run` to apply it once. An already migrated Session database needs no rewrite. Older role-based model configuration must be converted to named connections and Agent assignments using [Configuration](Configuration.md). Keep the original credentials in private storage.

```bash
"$CORE" portfolio list --include-archived --root "$COPY" --json
HOME="$TRIAL" "$HOST" web --port 1334 --root "$COPY"
```

Use a safe, offline trial with integrations disabled. Inspect existing Session IDs and related Portfolio IDs, Journal continuity, custom paths, historical backtests and the original Skill registry. A healthy Core-only instance opens Setup. Host evidence with a missing Session database requires recovery. A successful first start writes `harness.json` in the configured state directory. Core adoption alone leaves the host unbound.

Before updating Skills, stop the host and check for local edits to managed directories. Preserve those edits under a distinct fork name. Only a bound instance with an existing Session database accepts `--update`. This prevents a premature Skill install from creating state under the wrong paths. A fresh host can initialize with `--plain` before any model credentials are entered.

```bash
"$CORE" service stop --wait --root "$COPY"
HOME="$TRIAL" "$HOST" --update --root "$COPY"
"$HOST" upgrade check --root "$COPY" --json
```

Restart to load the updated catalog. Existing enabled flags, separate forks, custom Skills and historical prompts stay intact. Verify both [backup scopes](Backup_and_Recovery.md). After the rehearsal passes, take a fresh offline copy of the real instance and repeat the verified steps during one maintenance window.

## Rollback

Before any new business writes, stop all clients and Core Service and restore the saved 0.3.3 environment with its matching untouched root in a separate location. Retain the failed instance. If entries were added after switching, preserve both roots, compare operation IDs and economic facts on all affected portfolios, and reconcile the differences before resuming. Replacing a newer root with the older copy would discard those entries. Keep all writers stopped until the reconciliation is verified.
