"""Headroom middleware for Hermes Agent integration.

Hooks into the Hermes model call pipeline:
  - pre_model_call: compress tool output before sending to LLM
  - post_model_call: detect decompression requests and re-inject originals

Usage (in Hermes config.yaml):
    plugins:
      headroom:
        path: ~/agentic-context-stack/hermes/plugins/headroom
        enabled: true
"""

import os
import sys
from typing import Any, Dict, List, Optional, Callable

# Add the parent repo to the path
_REPO_DIR = os.path.join(os.path.dirname(__file__), "..", "..")
if _REPO_DIR not in sys.path:
    sys.path.insert(0, _REPO_DIR)

from headroom.compressor import HeadroomCompressor
from headroom.cache import HeadroomCache


class HeadroomPlugin:
    """Hermes plugin for Headroom compression middleware."""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        config = config or {}
        cache_path = config.get("cache_path")
        self.compressor = HeadroomCompressor(
            cache=HeadroomCache(db_path=cache_path),
            enabled=config.get("enabled", True),
            min_content_length=config.get("min_content_length", 100),
        )
        self._auto_decompress = config.get("auto_decompress", True)
        self._stats = {"pre_calls": 0, "post_calls": 0, "decompressions": 0}

    def pre_model_call(self, messages: List[Dict[str, Any]], **kwargs) -> List[Dict[str, Any]]:
        """Compress messages before sending to the LLM.

        Called by Hermes before each model invocation.
        """
        self._stats["pre_calls"] += 1
        if not self.compressor.enabled:
            return messages
        return self.compressor.compress_messages(messages)

    def post_model_call(self, response: str, **kwargs) -> str:
        """Handle decompression requests in model output.

        If the model returns a HEADROOM_GET marker, we intercept and
        inject the original content before returning the response.
        """
        self._stats["post_calls"] += 1
        if not self._auto_decompress:
            return response

        chunk_id = self.compressor.extract_decompression_request(response)
        if chunk_id:
            original = self.compressor.decompress(chunk_id)
            if original:
                self._stats["decompressions"] += 1
                # Replace the marker with the original content
                response = response.replace(
                    f"HEADROOM_GET:{chunk_id}" if f"HEADROOM_GET:{chunk_id}" in response else chunk_id,
                    f"\n<!-- HEADROOM: decompressed {chunk_id} -->\n{original}\n<!-- /HEADROOM -->",
                )
        return response

    def get_stats(self) -> Dict[str, Any]:
        """Return plugin statistics."""
        return {
            **self._stats,
            "compressor": self.compressor.stats(),
        }


# Hermes plugin entry point
plugin = HeadroomPlugin
