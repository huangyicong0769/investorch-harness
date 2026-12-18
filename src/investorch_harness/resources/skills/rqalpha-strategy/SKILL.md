---
name: rqalpha-strategy
description: Write, debug and compare daily RQAlpha strategies using InvestOrch. Use for signal timing, momentum horizons, parameter grids, cost sensitivity, data coverage, fill diagnostics and result verification.
metadata:
  version: "1.1.0"
version: "1.1.0"
---

# RQAlpha daily research

For a report review, check the cited artifacts and calculations before proposing a rerun. For a continuation, recover the previous inputs, decisions and outstanding cases. Before executing a strategy, read the [runtime contract](references/runtime.md) and the [operation guide](references/operations.md). For a comparison, also use the [worked two-horizon study](references/examples.md).

## Define the experiment

- Capture the universe and dated membership, interval, signal horizon, observation clock, cutoff, rebalance and exit schedule, allocation, initial capital and benchmark. Resolve routine settings from the effective configuration. Clarify changes to the research question, permissions or validity before proceeding with the affected step.
- Identify the variable under test. Keep everything else shared. Match prose, formula and code for valid-sample thresholds, missing data, error handling and targets. Use per-run overrides for study assumptions. Change future defaults only on explicit request.
- Check the configured source. For a native bundle, inspect the actual instruments, benchmark and warmup. Inspect predecessor and successor references when an ID disappears. In overlay mode use the documented coverage diagnostics. Verify independently supplied research inputs separately. Record gaps and their consequences before changing any symbol, date or source.

## Prepare and run

1. Review ordinary workspace Python files before execution. Keep strategy inputs stable throughout a run. The source snapshot records what was read for capture. If the working file changes during execution, the snapshot alone cannot establish which code ran.
2. Check the signal on hand-calculated samples, insufficient history, nontrading rows and malformed observations. A return over L exchange sessions needs L+1 completed closes with `skip_suspended=False`. Preserve any explicitly requested alternative definition.
3. Start with a representative case covering the earliest signal and relevant transitions. Inspect the saved request, snapshot, diagnostics and actual positions. Compare fills with independently calculated targets. Check blocked exits and search the execution log by date and symbol. A completed simulation can still fail a strategy check.
4. Expand to the remaining cases only after verifying the representative result. Use one invocation per case. Keep large matrices in bounded groups with explicit run IDs and outstanding cases. After a logic correction, repeat all affected comparisons.

## Report and resume

- Build a table from saved requests, strategy hashes, effective policy, run IDs, summaries and behavior checks. Identify the observation window, units, annualization convention and initial NAV. Include the first observed day's return. Keep CAGR differences in percentage points separate from geometric annual relative returns in percent.
- On a failure, record the original diagnostic, inputs and available artifacts. Isolate suspected symbols or dates in a labeled diagnostic variant while preserving the original study definition. Do not infer an unavailable cause from a generic error or missing log line.
- State which cases completed, which remain blocked and what the artifacts establish. Link the relevant outputs. Limit conclusions to the verified sample and simulation assumptions.
