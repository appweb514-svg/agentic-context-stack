"""Ponytail — Diff parser for analyzing git diffs.

Parses unified diff output into structured hunks with file paths,
line numbers, and added/removed lines for rule checking.
"""

import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass
class DiffHunk:
    """A single hunk within a diff."""
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: List[Tuple[str, str]]  # (prefix, content) where prefix is ' ', '+', or '-'
    file_path: str = ""


@dataclass
class DiffFile:
    """All hunks for a single file in a diff."""
    old_path: str
    new_path: str
    hunks: List[DiffHunk] = field(default_factory=list)

    @property
    def is_new_file(self) -> bool:
        return self.old_path == "/dev/null"

    @property
    def is_deleted(self) -> bool:
        return self.new_path == "/dev/null"


class DiffParser:
    """Parse unified git diff output."""

    def parse(self, diff_text: str) -> List[DiffFile]:
        """Parse a complete unified diff string into DiffFile objects."""
        if not diff_text.strip():
            return []

        files = []
        current_file: Optional[DiffFile] = None
        current_hunk: Optional[DiffHunk] = None

        for line in diff_text.split("\n"):
            # File header: diff --git a/... b/...
            if line.startswith("diff --git"):
                if current_file and current_file.hunks:
                    files.append(current_file)
                current_file = DiffFile(
                    old_path=self._extract_path(line, "a/"),
                    new_path=self._extract_path(line, "b/"),
                )
                current_hunk = None

            # --- a/... and +++ b/... — override paths for rename/new/delete
            elif line.startswith("--- "):
                if current_file:
                    path = line[4:].strip()
                    if path.startswith(("a/", "b/")):
                        path = path[2:]
                    current_file.old_path = path  # includes /dev/null for new files

            elif line.startswith("+++ "):
                if current_file:
                    path = line[4:].strip()
                    if path.startswith(("a/", "b/")):
                        path = path[2:]
                    current_file.new_path = path  # includes /dev/null for deleted files

            # Hunk header: @@ -a,b +c,d @@
            elif line.startswith("@@"):
                if current_hunk:
                    current_file.hunks.append(current_hunk)
                m = re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', line)
                if m:
                    current_hunk = DiffHunk(
                        old_start=int(m.group(1)),
                        old_count=int(m.group(2) or 1),
                        new_start=int(m.group(3)),
                        new_count=int(m.group(4) or 1),
                        lines=[],
                        file_path=current_file.new_path if current_file else "",
                    )
                else:
                    current_hunk = None  # malformed

            elif line.startswith(("--- ", "+++ ")):
                continue  # file change indicators

            elif current_hunk is not None:
                if line.startswith(" "):
                    current_hunk.lines.append((" ", line[1:]))
                elif line.startswith("+"):
                    current_hunk.lines.append(("+", line[1:]))
                elif line.startswith("-"):
                    current_hunk.lines.append(("-", line[1:]))
                elif line.startswith("\\"):
                    continue  # no newline at end of file
                else:
                    current_hunk.lines.append((" ", line))

        # Append last file
        if current_hunk and current_file:
            current_file.hunks.append(current_hunk)
        if current_file and current_file.hunks:
            files.append(current_file)

        return files

    def _extract_path(self, line: str, prefix: str) -> str:
        """Extract file path after a/ or b/."""
        idx = line.find(prefix)
        if idx == -1:
            return ""
        rest = line[idx + 2:]
        return rest.split()[0] if rest.split() else ""

    def format_diff_context(self, diff_files: List[DiffFile]) -> str:
        """Format parsed diff as a compact summary suitable for LLM review."""
        parts = []
        for f in diff_files:
            added = sum(1 for h in f.hunks for p, c in h.lines if p == "+")
            removed = sum(1 for h in f.hunks for p, c in h.lines if p == "-")
            status = "NEW" if f.is_new_file else ("DEL" if f.is_deleted else "MOD")
            parts.append(f"  {status} {f.new_path or f.old_path}  (+{added}/-{removed})")
        return "\n".join(parts) if parts else "  (no changes)"
