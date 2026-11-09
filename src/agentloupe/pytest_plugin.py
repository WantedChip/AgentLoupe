"""AgentLoupe pytest plugin entrypoint (v0.7.4).

Re-exports plugin hooks and fixtures from `agentloupe.ci.pytest_plugin`.
"""

from agentloupe.ci.pytest_plugin import (
    AgentLoupeBaseline,
    agentloupe_baseline,
    pytest_configure,
    pytest_pyfunc_call,
)

__all__ = [
    "AgentLoupeBaseline",
    "agentloupe_baseline",
    "pytest_configure",
    "pytest_pyfunc_call",
]
