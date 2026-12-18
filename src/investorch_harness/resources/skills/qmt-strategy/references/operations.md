# Prepare an observation script in InvestOrch Harness

Use `explore(operation="read")` to inspect `skills/qmt-strategy/assets/qmt_observation.py` and `skills/qmt-strategy/scripts/check_observation.py`. Read the [worked example](examples.md) before making a copy.

Choose a fresh Workspace path. Use `edit(operation="create")` through the approval policy to write the exact source, for example `qmt-observation/qmt_observation.py`. Read it back and compare it to the reviewed asset.

On macOS, if `exec_command` and the required local interpreter are available, request approval to run the following offline check from the Workspace.

```sh
uv run --offline --no-project python skills/qmt-strategy/scripts/check_observation.py
cmp skills/qmt-strategy/assets/qmt_observation.py qmt-observation/qmt_observation.py
```

Check each exit status independently. The checker exercises the bundled example with eight pure-function checks and five mock callbacks. A successful byte comparison connects that result to the saved copy. For an adapted script, inspect its source and update the tests before making claims about it. If execution is blocked, describe the pending checks and limit conclusions to static review.

No client connection or order submission is part of this exercise. Hand the verified file and [operator checklist](examples.md) to the user for review.
