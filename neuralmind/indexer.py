"""Git-aware indexing for NeuralMind.

Indexes only files changed on the current branch relative to main,
with branch isolation so experiments don't pollute the main index.
"""

import os
import re
import hashlib
import subprocess
from pathlib import Path
from typing import List, Optional, Tuple
from .config import NeuralMindConfig


def _run_git(cmd: List[str], cwd: str) -> str:
    """Run a git command and return stdout."""
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, timeout=30)
    if result.returncode != 0:
        raise RuntimeError(f"git error: {result.stderr.strip()}")
    return result.stdout.strip()


class GitIndexer:
    """Git-aware indexer that handles branch isolation."""

    def __init__(self, config: NeuralMindConfig):
        self.config = config
        self.repo_path = Path(config.repo_path).resolve()

    def _ensure_git_repo(self):
        """Raise if not a git repo."""
        if not (self.repo_path / ".git").exists():
            raise RuntimeError(f"{self.repo_path} is not a git repository")

    def current_branch(self) -> str:
        """Get current branch name."""
        return _run_git(["git", "rev-parse", "--abbrev-ref", "HEAD"], str(self.repo_path))

    def default_branch(self) -> str:
        """Detect the default branch (main, master, or whatever origin/HEAD points to)."""
        try:
            return _run_git(
                ["git", "symbolic-ref", "refs/remotes/origin/HEAD", "--short"],
                str(self.repo_path),
            ).replace("origin/", "")
        except RuntimeError:
            # Fallback
            for candidate in ["main", "master"]:
                try:
                    _run_git(["git", "rev-parse", "--verify", candidate], str(self.repo_path))
                    return candidate
                except RuntimeError:
                    continue
            return "main"

    def changed_files(self, base_branch: Optional[str] = None) -> List[str]:
        """Get files changed on the current branch vs base."""
        if base_branch is None:
            base_branch = self.default_branch()
        try:
            # Try merge-base for accurate diff
            merge_base = _run_git(
                ["git", "merge-base", base_branch, "HEAD"], str(self.repo_path)
            )
            files = _run_git(
                ["git", "diff", "--name-only", merge_base, "HEAD"], str(self.repo_path)
            )
        except RuntimeError:
            # Fallback: just diff against base
            files = _run_git(
                ["git", "diff", "--name-only", f"{base_branch}..HEAD"], str(self.repo_path)
            )
        if not files:
            return []
        return [f for f in files.split("\n") if f]

    def branch_files(self) -> List[str]:
        """Get all files on current branch (for full indexing)."""
        self._ensure_git_repo()
        files = _run_git(
            ["git", "ls-files"], str(self.repo_path)
        )
        if not files:
            return []
        return [f for f in files.split("\n") if f]

    def all_files(self) -> List[str]:
        """Get all tracked files."""
        return self.branch_files()

    def file_content(self, relative_path: str) -> str:
        """Read a file's current content."""
        full_path = self.repo_path / relative_path
        if full_path.exists():
            return full_path.read_text(encoding="utf-8", errors="replace")
        return ""

    def chunk_text(self, text: str, max_size: int = 512, overlap: int = 64) -> List[Tuple[str, int]]:
        """Split text into overlapping chunks of ~max_size lines or tokens.

        Returns list of (chunk_text, line_start) tuples.
        """
        lines = text.split("\n")
        if len(lines) <= max_size:
            return [("\n".join(lines), 0)]

        chunks = []
        step = max_size - overlap
        for i in range(0, len(lines), step):
            chunk = "\n".join(lines[i : i + max_size])
            if chunk.strip():
                chunks.append((chunk, i))
        return chunks

    def get_file_signature(self, relative_path: str) -> str:
        """Get a stable hash for a file's current content."""
        content = self.file_content(relative_path)
        return hashlib.sha256(content.encode()).hexdigest()
