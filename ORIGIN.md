# Source and attribution

InvestOrch Harness is derived from the Apache-2.0-licensed [InvestOrch Agent 0.3.3 tree](https://github.com/huangyicong0769/investorch-agent/tree/4cd79ca78b21941590625d10b3be793cdc2961ee), commit `4cd79ca78b21941590625d10b3be793cdc2961ee`. The original repository retains the full history and prior releases. The current Harness distribution uses [MITNC-1.1](LICENSE). See [NOTICE](NOTICE) and [third-party notices](THIRD_PARTY_NOTICES.md).

The `investorch_harness` Python package provides the `investorch-agent` command. The client uses the [InvestOrch Python API](https://github.com/huangyicong0769/investorch) for investment operations, persistence and backtesting. The client retains Session IDs, tool identities and `investorch.toml`.

## Bundled workflows

`investorch-portfolio`, `qmt-strategy` and `rqalpha-strategy` are adapted from [InvestOrch Skills](https://github.com/huangyicong0769/investorch-skills). The [inventory](vendor/skills.lock.json) records the source archive, digest, collection version and the files shipped with this client. The importer exposes `metadata.version` to the host reader and replaces the operation guide with the corresponding [host mapping](scripts/skill-overrides/). Harness leaves native market data provisioning to the operator. The importer omits the standalone bundle guide and adapts the research entry point accordingly.

The client also supplies `investorch-configuration`, `skill-creator` and `skill-installer`. See the [maintainer guide](docs/Publishing.md) for verification and updates.
