"""Hermes bridge — integrates the Agentic Context Stack with Hermes Agent.

Provides skill-loadable functions and plugin bindings.
"""

from typing import Any, Dict, Optional

from .core import AgenticContextStack


# Hermes skill interface — called when the skill is loaded
def on_skill_load(config: Optional[Dict] = None):
    """Called when the Hermes 'agentic-context-stack' skill is loaded.

    Initializes the stack and optionally indexes the current repo.
    """
    repo_path = (config or {}).get("repo_path", ".")
    auto_index = (config or {}).get("auto_index", True)

    acs = AgenticContextStack(repo_path=repo_path)

    if auto_index:
        try:
            acs.index_codebase()
        except Exception as e:
            print(f"[ACS] Auto-index skipped: {e}")

    return acs


# Convenience functions callable from Hermes
def query_context(task: str, n: int = 5) -> str:
    """Query NeuralMind for task-relevant context.

    Usable from Hermes prompts or skills.
    """
    from .hooks import get_acs
    acs = get_acs()
    results = acs.neuralmind.query(task, n=n)
    return acs.neuralmind.format_context(results)


def validate_diff(diff: str) -> str:
    """Validate a diff with Ponytail."""
    from .hooks import get_acs
    acs = get_acs()
    return acs.ponytail.format_report(acs.ponytail.validate(diff))


def compress_text(text: str) -> str:
    """Compress text with Headroom."""
    from .hooks import get_acs
    acs = get_acs()
    return acs.headroom.compress(text)


def workflow_stats() -> str:
    """Get current workflow statistics."""
    from .hooks import get_acs
    acs = get_acs()
    return acs.get_summary()
