"""Headroom — the core compression engine.

Intercepts model-bound content, detects token-heavy patterns,
replaces them with concise summaries + reversible chunk IDs,
and handles decompression requests.

Usage:
    from headroom.compressor import HeadroomCompressor

    hc = HeadroomCompressor()
    messages = hc.compress(messages)  # before sending to model
    original = hc.decompress("hr_abc123")  # on demand
"""

import re
import os
from typing import Dict, List, Optional, Tuple, Any
from pathlib import Path

from .patterns import PATTERNS, detect_pattern, get_pattern
from .cache import HeadroomCache, make_chunk_id


class HeadroomCompressor:
    """Reversible content compression for LLM-bound data."""

    def __init__(
        self,
        cache: Optional[HeadroomCache] = None,
        enabled: bool = True,
        min_content_length: int = 100,
        max_summary_lines_default: int = 10,
    ):
        self.cache = cache or HeadroomCache()
        self.enabled = enabled
        self.min_content_length = min_content_length
        self.max_summary_lines_default = max_summary_lines_default
        self._stats = {
            "total_compressed": 0,
            "total_original_tokens": 0,
            "total_compressed_tokens": 0,
            "total_decompressions": 0,
            "by_pattern": {},
        }

    def _count_tokens(self, text: str) -> int:
        """Rough token count (words / 0.75 ≈ tokens for code)."""
        words = len(text.split())
        return int(words / 0.75)

    def _summarize_block(
        self,
        content: str,
        pattern_name: str,
    ) -> Tuple[str, str]:
        """Compress a content block into a brief summary.

        Returns (summary_text, chunk_id).
        """
        pattern = PATTERNS.get(pattern_name, {})
        preserve_first = pattern.get("preserve_first_n_lines", 3)
        preserve_last = pattern.get("preserve_last_n_lines", 3)
        max_lines = pattern.get("max_summary_lines", 10)

        lines = content.split("\n")
        n = len(lines)

        # Extract key information
        preserved = []
        if preserve_first > 0 and n > preserve_first + preserve_last:
            preserved.extend(lines[:preserve_first])
            preserved.append("  ...")

        # Count significant lines
        if pattern_name == "build_log":
            # Count warnings, errors
            errors = len([l for l in lines if re.search(r"error|Error|ERROR", l)])
            warnings = len([l for l in lines if re.search(r"warning|Warning|WARNING", l)])
            preserved.append(f"  [{errors} errors, {warnings} warnings]")

        elif pattern_name == "test_output":
            # Extract summary line if present
            passed = len([l for l in lines if re.search(r"PASS|✓|passed|ok", l)])
            failed = len([l for l in lines if re.search(r"FAIL|✗|failed|FAILED", l)])
            skipped = len([l for l in lines if re.search(r"skipped|SKIP|SKIPPED", l)])
            preserved.append(f"  [{passed} passed, {failed} failed, {skipped} skipped]")

        elif pattern_name == "stacktrace":
            # Extract exception type and message
            for line in lines:
                if re.search(r"^(Traceback|Error:|panic:|RuntimeError|TypeError|ValueError|KeyError|AttributeError|SyntaxError)", line):
                    preserved.append(f"  {line.strip()}")
                    break

        elif pattern_name == "json_blob":
            # Show structure keys
            keys_found = set()
            for m in re.finditer(r'"(\w+)":', content):
                keys_found.add(m.group(1))
            key_sample = list(keys_found)[:10]
            preserved.append(f"  [{len(keys_found)} keys: {', '.join(key_sample)}]")
            preserved.append(f"  [{n} lines]")

        if preserve_last > 0 and n > preserve_first + preserve_last:
            preserved.append("  ...")
            preserved.extend(lines[-preserve_last:])

        # Truncate to max_lines
        summary_lines = preserved[:max_lines]
        summary = "\n".join(summary_lines)

        # Generate chunk ID
        chunk_id = make_chunk_id(content, prefix="hr")

        # Store in cache
        compressed_tokens = self._count_tokens(summary)
        self.cache.put(
            chunk_id=chunk_id,
            original=content,
            pattern=pattern_name,
            summary=summary,
            compressed_tokens=compressed_tokens,
        )

        return summary, chunk_id

    def compress(self, content: str) -> str:
        """Compress a string if it matches any heavy pattern.

        Returns the compressed version (or original if no pattern matches).
        """
        if not self.enabled or len(content) < self.min_content_length:
            return content

        pattern_name = detect_pattern(content)
        if not pattern_name:
            return content

        summary, chunk_id = self._summarize_block(content, pattern_name)

        original_tokens = self._count_tokens(content)
        compressed_tokens = self._count_tokens(summary)

        compressed = (
            f"<!-- HEADROOM: compressed ({pattern_name}) -->\n"
            f"{summary}\n"
            f"<!-- /HEADROOM [{chunk_id}] ({original_tokens}→{compressed_tokens}tok, "
            f"{int((1 - compressed_tokens / max(1, original_tokens)) * 100)}% saved) -->"
        )

        # Stats
        self._stats["total_compressed"] += 1
        self._stats["total_original_tokens"] += original_tokens
        self._stats["total_compressed_tokens"] += compressed_tokens
        self._stats["by_pattern"].setdefault(pattern_name, 0)
        self._stats["by_pattern"][pattern_name] += 1

        return compressed

    def compress_messages(self, messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Compress a list of message dicts (OpenAI/Anthropic format).

        Applies compression to 'content' fields of tool / assistant messages
        that contain tool outputs or verbose responses.
        """
        if not self.enabled:
            return messages

        compressed = []
        for msg in messages:
            if isinstance(msg.get("content"), str):
                msg["content"] = self.compress(msg["content"])
            elif isinstance(msg.get("content"), list):
                # Handle multi-part messages (Anthropic format)
                for i, part in enumerate(msg["content"]):
                    if isinstance(part, dict) and "text" in part:
                        msg["content"][i]["text"] = self.compress(part["text"])
            compressed.append(msg)

        return compressed

    def decompress(self, chunk_id: str) -> Optional[str]:
        """Retrieve original content by chunk_id.

        Returns None if the chunk is not in cache (expired or never cached).
        """
        self._stats["total_decompressions"] += 1
        return self.cache.get(chunk_id)

    def has_headroom_marker(self, text: str) -> bool:
        """Check if text contains a HEADROOM marker requesting decompression."""
        return "HEADROOM_GET:" in text or "hr_" in text and "decompress" in text.lower()

    def extract_decompression_request(self, text: str) -> Optional[str]:
        """Extract a chunk_id from a decompression request in model output.

        Detects patterns like:
          - HEADROOM_GET:hr_abc123
          - Please decompress hr_abc123
          - <!-- /HEADROOM [hr_abc123] -->
          - hr_abc123
        """
        # Main pattern: explicit request marker
        m = re.search(r"HEADROOM_GET:(\w+_\w+)", text)
        if m:
            return m.group(1)

        # Fallback: any hr_ chunk_id reference
        m = re.search(r"hr_[a-f0-9]{12}", text)
        if m:
            return m.group(0)

        return None

    def compression_ratio(self) -> float:
        """Overall compression ratio across all processed content."""
        orig = self._stats["total_original_tokens"]
        comp = self._stats["total_compressed_tokens"]
        if orig == 0:
            return 1.0
        return comp / orig

    def stats(self) -> Dict[str, Any]:
        """Return compression statistics."""
        return {
            **self._stats,
            "compression_ratio": f"{self.compression_ratio():.2%}",
            "savings_pct": f"{(1 - self.compression_ratio()) * 100:.1f}%",
            "cache": self.cache.stats(),
        }
