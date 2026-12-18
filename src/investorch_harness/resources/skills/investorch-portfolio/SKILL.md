---
name: investorch-portfolio
description: Identify InvestOrch portfolios, check balances or Ledger history, and record confirmed trades, capital flows, income, adjustments, corrections and paired transfers.
metadata:
  version: "1.2.0"
version: "1.2.0"
---

# InvestOrch Portfolio

Use [the operation guide](references/operations.md) for discovery, inputs and receipts. A portfolio tracks logical investment state. Cash may be negative and cannot establish a broker's buying power, frozen balance or settlement status. Trades record completed fills. This workflow cannot send orders.

## Before a write

1. Identify the intended instance and portfolio by durable ID. Compare the name, currency, status, description and strategy binding. If several portfolios match, clarify which to use. Check both IDs for transfers.
2. Read current cash, holdings and the latest Ledger entries. A bounded page with `has_older=true` leaves earlier facts unverified. Increase the limit up to the configured maximum or seek older evidence if that gap matters. Pause concurrent writers to the same portfolio.
3. Ground material facts in user instructions, confirmed conventions, authoritative records or deterministic calculation. Resolve checkable facts directly. Clarify missing trade quantity, price, fees, time, opening values, adjustment state, transfer cost or other facts that change the entry. Selecting a portfolio establishes only its identity.
4. Use exact decimal strings, including explicit zero fees. Preserve an unknown cost as `null`. Keep instrument code and market together, matching the existing identity. For historical facts use a timestamp with an explicit UTC offset. Omit the time only for a clearly current event, or to preserve a correction target's time.
5. Confirm the requested operation is authorized and use its normal approval path. Archived portfolios remain readable. Restore only with authorization before making changes.

## Choose the operation

| Fact | How to record it |
| --- | --- |
| New portfolio | Create metadata with a name and base currency. Bind a strategy by supplying its source path and parameters together. Binding never runs or deploys it. |
| Opening state | Initialize once before any history, with cash, positions or both. |
| Executed purchase or sale | Record a trade. See the [purchase and readback](references/examples.md) for the full arithmetic and receipt. |
| External capital | Use a signed cash flow, positive in and negative out. |
| Investment-generated cash | Record gross income, tax and other fee. Attribute to an instrument only when known. |
| Newly recognized state | Adjust to the resulting cash or position with the reason for the assertion. |
| Incorrect historical fact | Correct the specific entry with a reason and replacement. This appends a VOID and replacement and preserves the original row. |
| Internal movement | Use a single paired transfer between active portfolios in the same currency. Verify both sides. Do not correct one transfer leg, fabricate offsetting flows or edit storage. |

## Check the result

For metadata, read the same ID back. For every economic write, match `operation_id` and each `entry_id` against the Ledger, then check the full payload, economic time, cash and holdings. Audit order follows `sequence`. An earlier economic time can affect subsequent projected balances. An interrupted or ambiguous response might conceal a committed write. Inspect history before deciding whether another attempt is safe.

A portfolio may contain facts attributed to different broker accounts. The current interface has no account-selection field. If the required location is ambiguous, stop and report it. Never bypass that constraint through direct database access.
