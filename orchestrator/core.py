"""Orchestrator — the full pipeline controller.

Coordinates the 3 layers across the GLM 5.2 (frontier) → DeepSeek V4 Flash (execution) workflow:

1. GLM 5.2 writes plan → NeuralMind provides context
2. Headroom compresses the plan + context before sending to DeepSeek
3. DeepSeek executes → Headroom compresses logs
4. Ponytail validates the diff
5. GLM 5.2 reviews final output
"""

import os
import sys
import time
from typing import Any, Dict, List, Optional

from neuralmind.core import NeuralMind
from headroom.compressor import HeadroomCompressor
from headroom.cache import HeadroomCache
from ponytail.validator import PonytailValidator


class WorkflowStats:
    """Accumulates statistics across a workflow run."""

    def __init__(self):
        self.start_time = time.time()
        self.phases: Dict[str, float] = {}
        self.tokens_before_compression = 0
        self.tokens_after_compression = 0
        self.context_files_provided = 0
        self.ponytail_violations = 0
        self.ponytail_errors = 0
        self.headroom_compressions = 0
        self.decompressions = 0
        self.nm_query_time_ms = 0.0

    def phase_time(self, phase: str):
        """Context manager for timing a phase."""
        class _Timer:
            def __init__(self, stats, phase):
                self.stats = stats
                self.phase = phase
                self.start = 0.0
            def __enter__(self):
                self.start = time.time()
                return self
            def __exit__(self, *args):
                self.stats.phases[self.phase] = time.time() - self.start
        return _Timer(self, phase)

    def summary(self) -> str:
        total = time.time() - self.start_time
        parts = [f"[Workflow] {total:.1f}s total"]
        for phase, dur in self.phases.items():
            parts.append(f"  {phase}: {dur:.1f}s")
        parts.append(f"  NeuralMind: {self.context_files_provided} files")
        parts.append(f"  Headroom: {self.headroom_compressions} compressions ({self.decompressions} decompressions)")
        if self.tokens_after_compression > 0:
            ratio = self.tokens_after_compression / max(1, self.tokens_before_compression)
            parts.append(f"  Token ratio: {ratio:.1%}")
        parts.append(f"  Ponytail: {self.ponytail_violations} violations ({self.ponytail_errors} errors)")
        return "\n".join(parts)


class AgenticContextStack:
    """Full pipeline orchestrator wrapping all 3 layers.

    Designed to be called from Hermes skills, cron jobs, or standalone scripts.
    """

    def __init__(
        self,
        repo_path: str = ".",
        neuralmind: Optional[NeuralMind] = None,
        headroom: Optional[HeadroomCompressor] = None,
        ponytail: Optional[PonytailValidator] = None,
    ):
        self.repo_path = repo_path

        # Layer 1: NeuralMind
        self.neuralmind = neuralmind or NeuralMind(repo_path=repo_path)

        # Layer 2: Headroom
        self.headroom = headroom or HeadroomCompressor(
            cache=HeadroomCache(
                db_path=os.path.join(repo_path, ".cache_headroom", "headroom.db")
            )
        )

        # Layer 3: Ponytail
        self.ponytail = ponytail or PonytailValidator()

        # Workflow stats
        self.stats = WorkflowStats()

    def plan_phase(self, task: str) -> Dict[str, Any]:
        """Phase 1: Query context and prepare the plan.

        This is the GLM 5.2 step — it queries NeuralMind for relevant files,
        then formats the plan with context.
        """
        with self.stats.phase_time("plan"):
            # Query NeuralMind
            t0 = time.time()
            results = self.neuralmind.query(task)
            self.stats.nm_query_time_ms = (time.time() - t0) * 1000
            self.stats.context_files_provided = len(results)

            context = self.neuralmind.format_context(results)

            # Get Ponytail constraints for system prompt
            ponytail_prompt = self.ponytail.get_constraints_prompt()

            plan = {
                "task": task,
                "neuralmind_context": context,
                "ponytail_constraints": ponytail_prompt,
                "context_files": [r.file_path for r in results[:8]],
            }
            return plan

    def compress_for_execution(self, plan: Dict[str, Any]) -> str:
        """Phase 2: Compress the plan + context for the executor (DeepSeek).

        Headroom compresses the NeuralMind context and any heavy payloads
        before they reach the execution model.
        """
        with self.stats.phase_time("compress"):
            payload = self._format_executor_prompt(plan)

            # Count tokens before compression
            self.stats.tokens_before_compression = self._count_tokens(payload)

            # Compress
            compressed = self.headroom.compress(payload)

            self.stats.tokens_after_compression = self._count_tokens(compressed)
            self.stats.headroom_compressions += 1

            return compressed

    def validate_phase(self, diff: str) -> Dict[str, Any]:
        """Phase 3: Validate generated code with Ponytail.

        Returns dict with violations, report, and blocking status.
        """
        with self.stats.phase_time("validate"):
            violations = self.ponytail.validate(diff)
            report = self.ponytail.format_report(violations)

            self.stats.ponytail_violations = len(violations)
            self.stats.ponytail_errors = sum(
                1 for v in violations if v.severity == "error"
            )

            return {
                "violations": violations,
                "report": report,
                "has_errors": self.ponytail.has_errors(violations),
                "violation_count": len(violations),
                "error_count": self.stats.ponytail_errors,
            }

    def _format_executor_prompt(self, plan: Dict[str, Any]) -> str:
        """Format the plan into an executor prompt for DeepSeek."""
        parts = [f"# Task\n{plan['task']}\n"]

        if plan.get("neuralmind_context"):
            parts.append(f"# Relevant Context\n{plan['neuralmind_context']}\n")

        if plan.get("ponytail_constraints"):
            parts.append(f"# Constraints\n{plan['ponytail_constraints']}\n")

        if plan.get("context_files"):
            parts.append(f"# Files to Consider\n" +
                         "\n".join(f"  {f}" for f in plan["context_files"]))

        return "\n".join(parts)

    def _count_tokens(self, text: str) -> int:
        """Rough token estimate."""
        return int(len(text.split()) / 0.75)

    def get_summary(self) -> str:
        """Get a performance summary of the last workflow run."""
        return self.stats.summary()

    def index_codebase(self) -> int:
        """Convenience: index the codebase with NeuralMind."""
        print("[ACS] Indexing codebase...")
        count = self.neuralmind.index_current()
        print(f"[ACS] Indexed {count} chunks")
        return count

    def index_full(self) -> int:
        """Full index of the entire codebase."""
        print("[ACS] Full index...")
        count = self.neuralmind.index_full()
        print(f"[ACS] Indexed {count} chunks (full)")
        return count
