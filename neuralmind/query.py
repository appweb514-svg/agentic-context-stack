"""Query module for NeuralMind with branch-aware boosting.

When querying, results from the current branch are boosted (default 2x)
so the agent sees experiment-relevant files before base-branch files.
"""

from typing import Any, Dict, List, Optional, Tuple
from .config import NeuralMindConfig


class QueryResult:
    """A single query result with metadata."""

    def __init__(
        self,
        file_path: str,
        score: float,
        branch: str = "",
        chunk_index: int = 0,
        snippet: str = "",
        metadata: Optional[Dict[str, Any]] = None,
    ):
        self.file_path = file_path
        self.score = score
        self.branch = branch
        self.chunk_index = chunk_index
        self.snippet = snippet[:500]  # Keep snippets concise
        self.metadata = metadata or {}

    def __repr__(self) -> str:
        return (
            f"QueryResult(file={self.file_path}, score={self.score:.3f}, "
            f"branch={self.branch})"
        )


class QueryEngine:
    """Query engine with branch-boosted results."""

    def __init__(self, config: NeuralMindConfig, current_branch: str):
        self.config = config
        self.current_branch = current_branch
        self.boost_factor = config.branch_boost

    def boost_results(
        self,
        results: List[QueryResult],
    ) -> List[QueryResult]:
        """Boost scores for results from the current branch."""
        boosted = []
        for r in results:
            r.score *= (self.boost_factor if r.branch == self.current_branch else 1.0)
            boosted.append(r)
        # Re-sort after boosting
        boosted.sort(key=lambda r: r.score, reverse=True)
        return boosted

    @staticmethod
    def format_context(results: List[QueryResult], max_files: int = 5) -> str:
        """Format query results as a compact context block for the LLM.

        Outputs a concise, file-path-prefixed block suitable for injecting
        into the model's system prompt or context.
        """
        lines = ["<neuralmind_context>"]
        for r in results[:max_files]:
            lines.append(f"  {r.file_path}  (relevance: {r.score:.2f})")
            if r.snippet:
                # Only include the first line of the snippet as hint
                first_line = r.snippet.split("\n")[0]
                if first_line:
                    lines.append(f"    → {first_line[:120]}")
        lines.append("</neuralmind_context>")
        return "\n".join(lines)

    @staticmethod
    def format_brief(results: List[QueryResult]) -> str:
        """Ultra-compact format: just file paths with scores."""
        return ", ".join(f"{r.file_path}({r.score:.2f})" for r in results[:8])
