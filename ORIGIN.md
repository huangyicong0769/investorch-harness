# Source and attribution

InvestOrch Harness is derived from the Apache-2.0-licensed [InvestOrch Agent 0.3.3 tree](https://github.com/huangyicong0769/investorch-agent/tree/4cd79ca78b21941590625d10b3be793cdc2961ee), commit `4cd79ca78b21941590625d10b3be793cdc2961ee`. The original repository retains the full history and prior releases. See [LICENSE](LICENSE), [NOTICE](NOTICE) and [third-party notices](THIRD_PARTY_NOTICES.md).

The initial local snapshot contains the tracked `src/investorch/`, `frontend/`, `scripts/`, `tests/`, client documentation, packaging inputs and CI checks at that commit. It excludes the original publication workflows, release notes and dedicated Core design documents. It has no inherited remote, tags or publishing identity.

The namespace validation build is internal only. The application moves to `src/investorch_harness/` with `investorch-agent` as its command. Investment operations, persistence and backtesting move to the independent `investorch` package. Three investment workflows under `src/investorch/resources/skills/` move to InvestOrch Skills. Their host-specific operations remain here. The default instance name, `investorch.toml`, Session IDs and persisted tool identities are preserved.

## Investment workflow inputs

The reviewed `investorch-skills` 0.1.0 release archive is the sole source for `investorch-portfolio`, `qmt-strategy` and `rqalpha-strategy`. Its [lock file](vendor/skills.lock.json) records the SHA-256 digest and every generated file. The archive retains source attribution, license and notices. `scripts/bundle_skills.py` validates the archive, promotes `metadata.version` for the host reader and replaces only the operation guide in each Skill with a [host-specific mapping](scripts/skill-overrides/). The fourth standalone Skill remains in the independent collection.

The other three built-ins, `investorch-configuration`, `skill-creator` and `skill-installer`, remain host-owned. Updating the pinned archive is an explicit maintainer operation. No installer or client fetches development branches.
