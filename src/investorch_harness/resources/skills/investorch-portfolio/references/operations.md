# Portfolio tools in InvestOrch Harness

Use `get_core_status` to identify the shared Core 0.5 service for this Root. Use the registered Agent tools. Keep all writes on the normal approval path. If a required tool is unavailable, report which operation is blocked. Shell access grants no authority to work around a missing tool or an approval decision.

## Read

Call `list_portfolios(include_archived=true)` and identify the actual ID. Use `get_portfolio(portfolio_id=P)` for metadata and projected state. Read `get_portfolio_ledger(portfolio_id=P, limit=50)`. Check `total`, `returned` and `has_older`. The newest entries are returned in ascending audit order. Use `get_config` for `portfolio_tools.default_ledger_limit` and `portfolio_tools.max_ledger_limit`. Increase the limit only as needed.

## Choose a single approved write

Use `P` and `Q` below for identifiers obtained from the selected instance. Follow the exact SDK schema, including nullable arguments. Provide `effective_at` for historical facts. Preserve the user's decimal strings.

| Tool | Arguments |
| --- | --- |
| `create_portfolio` | `name` and `base_currency`, plus optional description or strategy binding |
| `update_portfolio` | `portfolio_id=P` and just the intended changes. Use `clear_description` and `clear_strategy_binding` for explicit removal |
| `archive_portfolio`, `restore_portfolio` | `portfolio_id=P` |
| `initialize_portfolio` | `portfolio_id=P`, confirmed `cash` and/or `positions` |
| `record_portfolio_trade` | Add `portfolio_id=P` to the trade object in the [worked purchase](examples.md) |
| `record_portfolio_cash_flow` | `portfolio_id=P` and signed `amount` |
| `record_portfolio_income` | `portfolio_id=P`, `gross_amount`, `tax`, `other_fee` and the optional paired `code` and `market` |
| `adjust_portfolio_cash` | `portfolio_id=P`, `resulting_amount`, `reason` |
| `adjust_portfolio_position` | `portfolio_id=P`, `code`, `market`, `resulting_quantity`, `resulting_total_cost`, `reason` |
| `correct_portfolio_entry` | `portfolio_id=P`, `target_entry_id`, `reason` and a typed `replacement` |
| `transfer_portfolio_cash` | `source_portfolio_id=P`, `destination_portfolio_id=Q`, `amount` |
| `transfer_portfolio_position` | The same two IDs, `code`, `market` and `quantity` |

A strategy binding requires the pair `strategy_source_path` and `strategy_parameters_json`. Supply a Workspace-relative file name and a JSON object encoded as a string. For corrections use the tool's exact `type` variant and its fields. Omitted correction time preserves the target's effective time.

Core calculates the proportional cost from the position at the effective time. Send the instrument and quantity for a position transfer. On readback verify both IDs, the common operation ID, matching quantities and the derived `transferred_cost`. Null indicates unknown cost. Zero is a known cost.

## Confirm the receipt

For the [worked purchase](examples.md), the approved trade has quantity `"100"`, price `"10.00"` and commission `"5.00"`. Verify the confirmed zeroes and timestamp. Inspect `operation_id`, `entries` and `states`. Read back the Portfolio and Ledger for each affected ID, including both ends of a transfer. The worked purchase should leave CNY 8,995.00 and 100 shares at CNY 1,005.00 total cost. A disconnected client can lose a receipt after a write commits. Reconcile the Ledger entries and operation IDs with the intended transaction before considering another call. Report unresolved results to the user. Never replay a write automatically.
