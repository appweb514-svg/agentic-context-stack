"""Ponytail — Auto-fixer for common violations.

Attempts to automatically fix common violations before reporting them
to the user. Currently handles dead code removal and simple replacements.
"""

import re
from typing import Dict, List, Optional, Tuple

from .constants import REPLACEMENT_MAP


class AutoFixer:
    """Applies auto-fixes for known violation patterns."""

    def fix_stdlib_replacement(self, code: str, lib: str, replacement: str) -> str:
        """Replace a PyPI import with its stdlib equivalent."""
        lines = code.split("\n")
        fixed = []
        for line in lines:
            # import requests → import urllib.request
            if re.match(rf'^\s*import\s+{re.escape(lib)}\s*$', line):
                fixed.append(line.replace(lib, replacement))
            # from requests import X → from urllib.request import X
            elif re.match(rf'^\s*from\s+{re.escape(lib)}', line):
                fixed.append(line.replace(lib, replacement))
            # code using requests.get → urllib.request.urlopen etc.
            # This is too complex for auto-fix — just flag it
            else:
                fixed.append(line)
        return "\n".join(fixed)

    def remove_dead_imports(self, code: str, used_names: set) -> str:
        """Remove imports not used in the code."""
        lines = code.split("\n")
        fixed = []
        for line in lines:
            stripped = line.strip()
            if stripped.startswith(("import ", "from ")):
                # Extract imported names
                names = set()
                m = re.match(r'import\s+(.+)', stripped)
                if m:
                    names = set(n.strip().split(" as ")[0].split(".")[0]
                               for n in m.group(1).split(","))
                m = re.match(r'from\s+(\S+)\s+import\s+(.+)', stripped)
                if m:
                    names.add(m.group(1).split(".")[0])
                    for n in m.group(2).split(","):
                        names.add(n.strip().split(" as ")[0])

                # Skip if any imported name is actually used
                if not names or not names & used_names:
                    continue  # Remove the line

            fixed.append(line)

        return "\n".join(fixed)

    def apply_all(self, code: str, violations: List) -> str:
        """Apply all auto-fixable rules to code."""
        result = code

        for v in violations:
            if v.rule_name == "stdlib_over_pypi" and v.auto_fix:
                # Extract lib name from the violation message
                m = re.search(r"Library '(\w+)' has a stdlib replacement: '(\w+)'", v.message)
                if m:
                    result = self.fix_stdlib_replacement(result, m.group(1), m.group(2))

        return result
