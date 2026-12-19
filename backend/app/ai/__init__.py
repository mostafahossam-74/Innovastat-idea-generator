from ..config import get_settings
from .claude import AIGenerationError, ClaudeAgent
from .mock import MockAgent

_agent = None


def get_agent():
    global _agent
    if _agent is None:
        _agent = ClaudeAgent() if get_settings().ai_mode == "claude" else MockAgent()
    return _agent


def set_agent(agent) -> None:
    """Override the agent (used by tests)."""
    global _agent
    _agent = agent


__all__ = ["AIGenerationError", "get_agent", "set_agent"]
