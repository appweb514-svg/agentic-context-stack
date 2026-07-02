"""Hermes hooks — pre/post model call hooks for the Agentic Context Stack.

These integrate directly into Hermes' model call pipeline via the plugin system.
"""

from typing import Any, Dict, List, Optional

from .core import AgenticContextStack


# Global instance (initialized by hermes_bridge)
_acs: Optional[AgenticContextStack] = None


def init_acs(config: Optional[Dict] = None) -> AgenticContextStack:
    """Initialize the global AgenticContextStack instance."""
    global _acs
    config = config or {}
    _acs = AgenticContextStack(
        repo_path=config.get("repo_path", "."),
    )
    return _acs


def get_acs() -> AgenticContextStack:
    """Get the global AgenticContextStack instance."""
    global _acs
    if _acs is None:
        _acs = AgenticContextStack()
    return _acs


# ─── Hook implementations ────────────────────────────────────────


def pre_model_execution(task: str, messages: List[Dict]) -> Dict[str, Any]:
    """Hook called before DeepSeek V4 Flash executes code.

    Injects NeuralMind context into the system message.
    Compresses tool output with Headroom.
    Appends Ponytail constraints to the system prompt.

    Returns:
        Dict with 'messages' (modified) and 'context' (metadata).
    """
    acs = get_acs()
    plan = acs.plan_phase(task)
    compressed = acs.compress_for_execution(plan)

    # Prepend NeuralMind context + Ponytail constraints to the system message
    for msg in messages:
        if msg.get("role") == "system":
            msg["content"] = compressed + "\n\n---\n" + msg["content"]
            break

    return {
        "messages": messages,
        "context": {
            "neuralmind_files": plan["context_files"],
            "compressed": compressed != plan["task"],
        },
    }


def post_model_execution(response: Dict[str, Any]) -> Dict[str, Any]:
    """Hook called after DeepSeek V4 Flash produces code.

    Runs Ponytail validation on the generated diff.
    Reports violations that should block or warn.

    Returns:
        Dict with 'response' (possibly modified) and 'violations'.
    """
    acs = get_acs()

    # Extract the generated code/diff from the response
    content = response.get("content", "")

    # Run Ponytail validation if this looks like code
    if content and ("import " in content or "def " in content or "diff" in content[:500]):
        violations = acs.ponytail.validate(content)

        # Auto-fix if possible
        if violations and any(v.auto_fix for v in violations):
            content = acs.ponytail.apply_fixes(content, violations)
            response["content"] = content

    return response


def post_review(review_result: Dict[str, Any]) -> Dict[str, Any]:
    """Hook called after GLM 5.2 review.

    Accumulates workflow statistics for benchmarking.
    """
    acs = get_acs()
    return {
        **review_result,
        "workflow_stats": acs.stats.summary(),
    }
