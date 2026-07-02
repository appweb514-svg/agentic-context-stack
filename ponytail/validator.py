"""Ponytail — Main validator entry point.

Usage:
    from ponytail.validator import PonytailValidator

    pv = PonytailValidator()
    violations = pv.validate(diff_text)
    pv.apply_fixes(code, violations)
    print(pv.format_report(violations))
"""

from typing import Dict, List, Optional

from .rules_engine import RuleEngine, Violation
from .fixer import AutoFixer


class PonytailValidator:
    """High-level validator combining rules engine and fixer."""

    def __init__(self, repo_context: Optional[Dict] = None):
        self.engine = RuleEngine(repo_context=repo_context)
        self.fixer = AutoFixer()

    def validate(self, diff_text: str) -> List[Violation]:
        """Validate a git diff against all Ponytail rules.

        Args:
            diff_text: Unified git diff output.

        Returns:
            List of Violation objects sorted by severity.
        """
        violations = self.engine.validate(diff_text)
        # Sort: errors first, then warnings, then info
        severity_order = {"error": 0, "warning": 1, "info": 2}
        violations.sort(key=lambda v: (severity_order.get(v.severity, 3), v.rule_name))
        return violations

    def apply_fixes(self, code: str, violations: List[Violation]) -> str:
        """Apply all auto-fixable fixes to code."""
        return self.fixer.apply_all(code, violations)

    def format_report(self, violations: List[Violation]) -> str:
        """Format violations as a report suitable for LLM/CLI output."""
        return self.engine.format_violations(violations)

    def get_constraints_prompt(self) -> str:
        """Get a system-prompt block that encodes Ponytail constraints."""
        return self.engine.get_rules_summary_for_prompt()

    def has_errors(self, violations: List[Violation]) -> bool:
        """Check if any errors exist (auto-blocking violations)."""
        return any(v.severity == "error" for v in violations)
