"""Tests exercise the real SDK against controlled models. Never export test traces."""

from agents import set_tracing_disabled

set_tracing_disabled(True)
