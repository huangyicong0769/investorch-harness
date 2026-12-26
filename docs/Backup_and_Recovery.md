# Offline backup and recovery

[简体中文](Backup_and_Recovery.zh-CN.md)

Stop every process using the instance, including Web, TUI, plain console, Core writers and background tasks. Preserve a separate, private copy of the complete root and external data before upgrading. Include SQLite sidecars and historical migration archives in that private copy.

| Contents | `investorch backup create` | `investorch-agent backup create` |
| --- | --- | --- |
| Scope in a new manifest | `core` | `full` |
| `core.toml`, Portfolio database and business Workspace files | Included | Included |
| Backtest results | Included unless `--exclude-artifacts` | Same |
| Session database, Journal, Skill registry and installed Skills, Memory, host marker if present | Excluded | Included |
| `investorch.toml` | Excluded | Redacted unless `--include-sensitive-config` |
| `mcp.toml` | Excluded | Only with `--include-sensitive-config` |
| Market-data bundle, external source credentials, symlinks, host job outputs, logs, historical migration archives | Keep separately | Keep separately |

When a Workspace, state or backtest directory is a symbolic link, the archive records its resolved relative path in the copy of `core.toml`. The original settings stay intact. Restore creates ordinary directories. Links inside the Workspace are skipped. If a database or another required file is itself a link, back up an offline copy with regular files at those locations.

A ZIP is unencrypted. Workspace files, Journal text, embedded images and user-created Skills can contain sensitive data. The redacted option removes known configuration secrets. Inspect all other content before sharing an archive. Store sensitive backups privately and never publish them with software releases.

## Create and inspect

After closing clients, inspect the queue with `investorch service status --root "$ROOT" --json`. For a running service, coordinate downtime and run `investorch service stop --wait --root "$ROOT"` to drain accepted work. If already stopped, proceed directly to backup. Business queries can start the service again. Forced shutdown cancels tasks and requires explicit authorization. A running service blocks full backup. Archives exclude service endpoints, tokens and service logs.

Set `ROOT` to the absolute instance directory. Set `OUT` to a private, existing directory outside it. Choose a new filename every time. An older root needs [explicit adoption](Upgrade.md) before a new-format backup.

```bash
investorch-agent doctor --root "$ROOT" --json
investorch-agent backup create --root "$ROOT" --output "$OUT/full.zip"
investorch-agent backup verify "$OUT/full.zip"
investorch backup create --root "$ROOT" --output "$OUT/business.zip"
investorch backup verify "$OUT/business.zip"
```

Review `scope`, `layout`, `files`, the SQLite versions, exclusions and warnings. The client provides its own redacted configuration and delegates the single offline backup operation to Core. The verifier accepts the historical v1 archive and the new v2 scopes. It checks the declared inventory, paths, hashes and database structure. It cannot establish who created an archive. Check its provenance separately.

## Recover into a new location

Use an absent or empty directory. Do not extract by hand over a running instance.

```bash
investorch-agent backup restore "$OUT/full.zip" --destination "$OUT/recovered"
investorch-agent doctor --root "$OUT/recovered" --json
investorch portfolio list --include-archived --root "$OUT/recovered" --json
```

For a business-only archive use `investorch backup restore` and inspect it with `investorch doctor`. A v1 restoration may need `migrate instance`. Restore excluded market data and the required private configuration separately. A redacted recovery can return to Setup. Check custom paths, balances, latest sequences, strategy files and prior runs. For a full recovery also compare Session links, Journal contents, disabled and custom Skills and Memory. Retain the source until the independent copy is verified.

For a disposable rehearsal in a prepared checkout, run `uv run --locked python scripts/qualify_management_storage.py`. It compares both scopes, redacted and sensitive recovery, custom job directory exclusions and source file hashes. It uses synthetic data and makes no provider calls.
