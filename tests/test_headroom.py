"""Tests for Headroom."""

import os
import sys
from pathlib import Path

# Add repo root
_REPO = Path(__file__).parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from headroom.compressor import HeadroomCompressor, detect_pattern
from headroom.cache import HeadroomCache, make_chunk_id


def test_detect_pattern():
    """Test pattern detection."""
    # Build log (must be >200 chars for build_log pattern)
    build_log = "make[2]: Entering directory '/src'\n" * 10 + "compilation error: foo\n" * 5
    assert detect_pattern(build_log) == "build_log"

    # Test output
    assert detect_pattern(
        "PASS: test_auth\nFAIL: test_login\n" * 15
    ) == "test_output"

    # Stack trace
    assert detect_pattern(
        "Traceback (most recent call last):\n"
        '  File "test.py", line 10, in <module>\n' * 10
    ) == "stacktrace"

    # JSON blob
    long_json = '{"users": [{"id": 1, "name": "Alice"}, {"id": 2, "name": "Bob"}], ' * 10
    long_json += '"done": true}'
    assert detect_pattern(long_json) == "json_blob"

    # Short content should not match
    assert detect_pattern("hello world") is None


def test_compression():
    """Test compression ratio and reversibility."""
    hc = HeadroomCompressor(cache=HeadroomCache(":memory:"))

    # Short content: not compressed
    short = "hello world"
    assert hc.compress(short) == short

    # Build log: compressed
    build_log = "\n".join([
        "[ 50%] Building CXX object src/main.cpp",
        "error: 'undefined_var' was not declared in this scope",
        "    undefined_var = 42;",
        "    ^",
        "1 error generated.",
        "make[2]: *** [src/CMakeFiles/main.dir/main.cpp.o] Error 1",
        "make[1]: *** [src/CMakeFiles/main.dir/all] Error 2",
    ])
    compressed = hc.compress(build_log)
    assert "HEADROOM" in compressed
    assert "build_log" in compressed
    assert len(compressed) < len(build_log), "Compressed should be smaller"

    # Verify cache stats
    stats = hc.stats()
    assert stats["total_compressed"] > 0


def test_decompression():
    """Test decompression on demand."""
    hc = HeadroomCompressor(cache=HeadroomCache(":memory:"))

    # Must match a pattern (stacktrace: >100 chars, with Error:)
    original = "Traceback (most recent call last):\n" \
               '  File "app.py", line 10, in run\n' * 30
    compressed = hc.compress(original)
    assert "HEADROOM" in compressed

    # Extract chunk ID from compression marker
    import re
    m = re.search(r'\[(hr_[a-f0-9]+)\]', compressed)
    assert m, "Should contain a chunk ID"

    chunk_id = m.group(1)
    decompressed = hc.decompress(chunk_id)
    assert decompressed is not None
    assert len(decompressed) == len(original)


def test_compress_messages():
    """Test compressing message lists (OpenAI format)."""
    hc = HeadroomCompressor(cache=HeadroomCache(":memory:"))

    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Write code"},
        {"role": "tool", "content": "PASS: test_feature\nFAIL: test_other\n" * 20},
    ]

    compressed = hc.compress_messages(messages)
    assert "HEADROOM" in compressed[2]["content"]
    assert compressed[0]["content"] == messages[0]["content"]  # system unchanged


if __name__ == "__main__":
    test_detect_pattern()
    test_compression()
    test_decompression()
    test_compress_messages()
    print("All Headroom tests passed!")
