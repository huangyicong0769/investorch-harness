---
name: qmt-strategy
description: Write or review observation-only Big QMT built-in Python strategies for manual deployment. Use for callback timing, historical signals, diagnostics and conversion from daily backtests.
metadata:
  version: "1.2.0"
version: "1.2.0"
---

# Big QMT strategy authoring

Produce a source file for human review in the Big QMT client. This workflow has no broker connection or order bridge. Review the [client reference](references/big-qmt.md) for lifecycle and data semantics and use the [file and test instructions](references/operations.md) to prepare the deliverable.

1. Establish the target client build, embedded Python, asset class, instrument IDs, bar period, signal cutoff and intended action time. Confirm whether the study uses historical playback or a fixed snapshot. MiniQMT examples use a different interface.
2. Separate calculations from callbacks. Use `init(ContextInfo)` for initialization and `handlebar(ContextInfo)` for event logic. A forming bar may trigger several calls. For a rolling strategy, derive the cutoff from each simulated bar and use only information then available. Preserve the original strategy's warmup, valid-observation rules, adjustment choice and rebalance schedule.
3. Keep generated artifacts in observation mode by default. Log version, symbol, observed bar timestamp, inputs, proposed intent and errors. Skip missing, stale, invalid or insufficient observations. Avoid credentials and full account identifiers. If the user requests a separate executable design, clarify account, mode, timing, units, rejection handling and human activation. Never place orders or activate trading from this workflow.
4. Check syntax, verify calculations on local fixtures and read back the saved source. See the [six-close example](references/examples.md) for the fixed historical observer. Keep local simulation evidence distinct from checks in a broker build.
5. Give the operator the file and a review checklist for the client, bar coverage, timing, subscriptions, duplicate callbacks, restarts and expected dry-run logs. Actual client deployment, startup and shutdown stay with the operator.
