from typing import Any

from agents import RunContextWrapper

from investorch_harness.config import is_core_key
from investorch_harness.context import AgentContext
from investorch_harness.tools.errors import tool


@tool
def get_config(context: RunContextWrapper[AgentContext], key: str | None = None) -> Any:
    """
    Read the current effective application configuration.

    Secret values are always redacted.

    Args:
        key:
            Optional dotted config key, for example
            "agents.main.name" or "runtime.max_turns".

            If omitted, return the complete effective
            configuration.
    """
    config = context.context.config.snapshot(refresh_core=key is None or is_core_key(key))

    if key is None:
        return config.public()

    return {
        "key": key,
        "value": config.get(key),
    }


@tool(needs_approval=True)
def update_config(
    context: RunContextWrapper[AgentContext], key: str, value: str | bool | int | float, persist: bool = True
) -> dict[str, Any]:
    """
    Update an application configuration value.

    This operation uses the configured approval policy.

    Args:
        key:
            Dotted config key, for example
            "runtime.max_turns" or "interaction.follow_up_behavior".

        value:
            New string, boolean, integer, or floating-point value.

        persist:
            If true, save business values to core.toml or host values to investorch.toml.
            If false, change this Harness process only. Core queue, Worker, inspection
            and artifact settings require persist=true.
    """
    if key.split(".", 1)[0] in {"models", "agents", "secrets", "permission", "auth"}:
        raise ValueError("Model, credential and permission settings cannot be modified through the Agent config tool.")

    return context.context.config.update(
        key,
        value,
        persist=persist,
    )
