"""NeuralMind — Semantic persistent memory for AI coding agents.

Persistent, git-aware memory over a codebase that serves a small,
targeted slice of files + relations per request, with branch isolation
so experiments don't pollute the main branch's semantic understanding.

Usage:
    from neuralmind.core import NeuralMind
    nm = NeuralMind(repo_path="/path/to/repo")
    nm.index_current()
    results = nm.query("refactor the authentication middleware")
"""
