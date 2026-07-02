"""Headroom patterns — compression pattern definitions and detection.

This module has NO imports from .compressor to avoid circular imports.
"""

import re
from typing import Dict, Optional, List


# Built-in compression patterns
PATTERNS: Dict[str, dict] = {
    "build_log": {
        "name": "build_log",
        "description": "Compiler/build tool output with warnings, errors, and progress lines",
        "min_length": 200,
        "max_summary_lines": 10,
        "compression_ratio_target": 0.10,
        "preserve_first_n_lines": 5,
        "preserve_last_n_lines": 5,
        "triggers": [
            r"make\[\d+\]", r"gcc|g\+\+|clang|swiftc", r"Compiling |Build |Linking ",
            r"ccache|cmake|ninja", r"cargo build", r"go build",
            r"npm (run|build)", r"yarn (run|build)", r"pnpm (run|build)",
            r"pip install", r"poetry install", r"bundle install",
            r"\d+ (warning|error)",
        ],
    },
    "test_output": {
        "name": "test_output",
        "description": "Test runner output with PASS/FAIL lines and coverage",
        "min_length": 150,
        "max_summary_lines": 15,
        "compression_ratio_target": 0.12,
        "preserve_first_n_lines": 2,
        "preserve_last_n_lines": 5,
        "triggers": [
            r"PASS|FAIL|✓|✗|\bOK\b|\bKO\b",
            r"test_|_test|spec_|_spec",
            r"pytest|jest|rspec|mocha|vitest|go test",
            r"\d+ passed|\d+ failed|\d+ skipped",
            r"Test Suites:|Tests:",
            r"coverage|% covered",
        ],
    },
    "json_blob": {
        "name": "json_blob",
        "description": "Large JSON payloads",
        "min_length": 500,
        "max_summary_lines": 8,
        "compression_ratio_target": 0.08,
        "preserve_first_n_lines": 2,
        "preserve_last_n_lines": 1,
        "triggers": [
            r"\".*\":\s*[{\[]",
        ],
    },
    "stacktrace": {
        "name": "stacktrace",
        "description": "Stack traces with file paths and line numbers",
        "min_length": 100,
        "max_summary_lines": 6,
        "compression_ratio_target": 0.08,
        "preserve_first_n_lines": 3,
        "preserve_last_n_lines": 1,
        "triggers": [
            r"Traceback \(most recent call last\)",
            r"Error:.*\n.*\(.*\.\w+:\d+\)",
            r"^\s+at .*\(.*\.\w+:\d+\)",
            r"^\s+File \".*\.\w+\", line \d+",
            r"panic:",
            r"RuntimeError|TypeError|ValueError|KeyError|AttributeError",
        ],
    },
    "rag_results": {
        "name": "rag_results",
        "description": "RAG/search results with document chunks and scores",
        "min_length": 400,
        "max_summary_lines": 12,
        "compression_ratio_target": 0.15,
        "preserve_first_n_lines": 1,
        "preserve_last_n_lines": 1,
        "triggers": [
            r"score:?\s*[\d.]+", r"relevance:?\s*[\d.]+",
            r"<context>|</context>|\[context\]",
            r"Document \d+|Chunk \d+",
        ],
    },
    "pip_npm_install": {
        "name": "pip_npm_install",
        "description": "Package manager install logs",
        "min_length": 300,
        "max_summary_lines": 8,
        "compression_ratio_target": 0.05,
        "preserve_first_n_lines": 3,
        "preserve_last_n_lines": 3,
        "triggers": [
            r"pip install|npm install|yarn add|pnpm add",
            r"Collecting |Downloading |Installing ",
            r"added \d+ package|installed \d+ package",
            r"Resolving dependencies",
        ],
    },
    "linter_output": {
        "name": "linter_output",
        "description": "Linter output with line-by-line violations",
        "min_length": 200,
        "max_summary_lines": 10,
        "compression_ratio_target": 0.10,
        "preserve_first_n_lines": 3,
        "preserve_last_n_lines": 2,
        "triggers": [
            r":\d+:\d+: (error|warning|info)",
            r"\d+ problems? \(\d+ errors?",
            r"flake8|pylint|eslint|prettier|black|ruff",
        ],
    },
}


def detect_pattern(content: str) -> Optional[str]:
    """Detect which compression pattern matches the content.

    Returns the pattern name or None.
    """
    if not content or len(content) < _min_length_of_all():
        return None
    for name, pattern in PATTERNS.items():
        triggers: List[str] = pattern.get("triggers", [])
        min_len = pattern.get("min_length", 200)
        if len(content) < min_len:
            continue
        for trigger in triggers:
            if re.search(trigger, content, re.MULTILINE):
                return name
    return None


def _min_length_of_all() -> int:
    """Smallest min_length across all patterns."""
    return min(p.get("min_length", 200) for p in PATTERNS.values())


def get_pattern(name: str) -> dict:
    """Get a pattern dict by name."""
    return PATTERNS.get(name, {})
