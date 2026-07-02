"""Ponytail — Rules engine for checking generation constraints."""
import re
from typing import Dict, List, Optional
from .diff_parser import DiffParser, DiffFile, DiffHunk
from .constants import REPLACEMENT_MAP, _STDLIB_MODULES
from .fixer import AutoFixer


class Violation:
    """A detected violation of a rule."""

    def __init__(
        self,
        rule_name: str,
        severity: str,
        message: str,
        file_path: str = "",
        line: int = 0,
        snippet: str = "",
        auto_fix: str = "",
    ):
        self.rule_name = rule_name
        self.severity = severity
        self.message = message
        self.file_path = file_path
        self.line = line
        self.snippet = snippet[:200]
        self.auto_fix = auto_fix

    def __repr__(self) -> str:
        sev = {"error": "⛔", "warning": "⚠️", "info": "ℹ️"}.get(self.severity, "•")
        return f"{sev} [{self.rule_name}] {self.message}"

    def to_dict(self) -> dict:
        return {
            "rule_name": self.rule_name,
            "severity": self.severity,
            "message": self.message,
            "file_path": self.file_path,
            "line": self.line,
            "auto_fixable": bool(self.auto_fix),
        }


class RuleEngine:
    """Evaluates Ponytail rules against diffs and repo context."""

    def __init__(self, repo_context: Optional[Dict] = None):
        self.parser = DiffParser()
        self.fixer = AutoFixer()
        self.repo_context = repo_context or {}
        self._recent_diff_text = ""

    def validate(self, diff_text: str) -> List[Violation]:
        """Run all rules against a diff."""
        self._recent_diff_text = diff_text  # Store for JUSTIFICATION checking
        violations = []
        diff_files = self.parser.parse(diff_text)

        for df in diff_files:
            # Check new files
            if df.is_new_file:
                viol = self._check_new_file(df)
                violations.extend(viol)

            # Check each hunk
            for hunk in df.hunks:
                viol = self._check_hunk(hunk, df)
                violations.extend(viol)

        return violations

    def _check_new_file(self, df: DiffFile) -> List[Violation]:
        """Check new file rules."""
        violations = []
        path = df.new_path

        # Rule: no_new_utils_file
        if re.search(r'/util[s]?[._]|/helper[._]|/common[._]|/base[._]', path):
            violations.append(Violation(
                rule_name="no_new_utils_file",
                severity="error",
                message=f"New utility file '{path}'. Extend existing utilities instead.",
                file_path=path,
            ))

        return violations

    def _check_hunk(self, hunk: DiffHunk, df: DiffFile) -> List[Violation]:
        """Run rules against a single hunk."""
        violations = []
        line_num = hunk.new_start

        for prefix, content in hunk.lines:
            if prefix == "+":
                viol = self._check_added_line(content, line_num, df)
                violations.extend(viol)
                line_num += 1
            elif prefix == " ":
                line_num += 1

        return violations

    def _check_added_line(self, line: str, line_num: int, df: DiffFile) -> List[Violation]:
        """Run rules against a single added line."""
        violations = []
        stripped = line.strip()

        # Rule: no_new_deps_without_justification + stdlib_over_pypi
        if stripped.startswith(("import ", "from ")):
            m = re.match(r'(?:from|import)\s+(\S+)', stripped)
            if m:
                lib = m.group(1).split(".")[0]
                if lib not in _STDLIB_MODULES:
                    # Check if there's a JUSTIFICATION in the diff context
                    has_justification = "JUSTIFICATION:" in self._recent_diff_text

                    replacement = REPLACEMENT_MAP.get(lib)
                    if replacement:
                        violations.append(Violation(
                            rule_name="stdlib_over_pypi",
                            severity="warning",
                            message=f"Library '{lib}' has a stdlib replacement: "
                                    f"'{replacement}'. Use stdlib unless justified.",
                            file_path=df.new_path,
                            line=line_num,
                            snippet=stripped,
                            auto_fix=f"Replace '{lib}' with '{replacement}'",
                        ))
                    elif not has_justification:
                        violations.append(Violation(
                            rule_name="no_new_deps_without_justification",
                            severity="error",
                            message=f"New dependency '{lib}' added "
                                    f"without JUSTIFICATION comment.",
                            file_path=df.new_path,
                            line=line_num,
                            snippet=stripped,
                        ))

        # Rule: prefer_config_over_hardcode (obvious magic values)
        simple_assign = re.match(r'^([a-z_][a-z0-9_]*)\s*=\s*(\d+(?:\.\d+)?)$', stripped)
        if simple_assign and not stripped.startswith(("i", "j", "k", "n", "x", "y", "z")):
            var_name = simple_assign.group(1)
            value = simple_assign.group(2)
            if not var_name.upper() == var_name:  # not already a constant
                pass  # Too high false-positive — defer to LLM review

        return violations

    def get_rules_summary_for_prompt(self) -> str:
        """Return a compact rules summary for system prompt injection."""
        lines = [
            "Apply these Ponytail constraints to your code:",
            "",
        ]
        rules_info = [
            ("error", "no_new_deps_without_justification",
             "New imports need a JUSTIFICATION comment"),
            ("warning", "stdlib_over_pypi",
             "Prefer stdlib (os, json, re, etc.) over PyPI libs"),
            ("error", "no_new_utils_file",
             "Don't create new util files — extend existing ones"),
            ("warning", "minimal_diff",
             "Prefer surgical edits over rewrites"),
            ("info", "comment_required_for_complex",
             "Complex logic needs 'why' comments"),
        ]
        symbols = {"error": "⛔", "warning": "⚠️", "info": "ℹ️"}
        for sev, name, desc in rules_info:
            lines.append(f"  {symbols.get(sev, '•')} {desc}")
        return "\n".join(lines)

    def format_violations(self, violations: List[Violation]) -> str:
        """Format violations as a compact LLM-readable report."""
        if not violations:
            return "[Ponytail] ✅ No violations — code passes all constraints."

        lines = ["[Ponytail] Constraint violations:"]
        for v in violations:
            loc = f"{v.file_path}:{v.line}" if v.file_path else ""
            sev = {"error": "⛔", "warning": "⚠️", "info": "ℹ️"}.get(v.severity, "•")
            lines.append(f"  {sev} [{v.rule_name}] {v.message}  ({loc})")
            if v.auto_fix:
                lines.append(f"     Fix: {v.auto_fix}")
        return "\n".join(lines)
