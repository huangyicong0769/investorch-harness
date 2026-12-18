# Maintenance scope

[简体中文](InvestOrch_Agent_Product_Roadmap.zh-CN.md)

The 0.1.x Harness line is an experimental client for the independently released Core. Its maintenance scope covers existing Session workflows, HTTP and terminal clients, model integrations, permissions, workspace tools, bundled Skill integration, recovery and compatibility with Core 0.4.x.

| Owner | Changes reviewed there |
| --- | --- |
| InvestOrch Core | Portfolio operations and storage, business configuration, backtesting, CLI and backup primitives |
| InvestOrch Skills | Portable investment procedures, examples, strategy assets and compatibility metadata |
| InvestOrch Harness | SDK tool declarations, approvals, UI, host operations, connection and Session state |

Preserve behavior during extraction. Existing business defects belong in separate Core changes with independent review and regression tests. New host adapters, a dedicated investment-only Web client and additional server protocols remain outside this release.

See [architecture](InvestOrch_Agent_Architecture.md), [runtime contracts](Runtime_Session_Execution_Model.md), [source provenance](../ORIGIN.md) and [release notes](releases/0.1.0.md).
