"""Embedding interface for NeuralMind.

Supports multiple backends:
  1. llama.cpp (mxbai-embed-large) — local, fast, private
  2. OpenAI / compatible API — remote, higher quality
  3. Dummy (numpy random) — for testing without models
"""

import hashlib
from typing import List, Optional
from .config import NeuralMindConfig


class EmbedderBase:
    """Abstract embedding interface."""

    def embed(self, texts: List[str]) -> List[List[float]]:
        """Embed a list of texts into vectors."""
        raise NotImplementedError

    @property
    def dimension(self) -> int:
        return 1024


class DummyEmbedder(EmbedderBase):
    """Dummy embedder for testing — returns random vectors."""

    def __init__(self, dim: int = 1024):
        import numpy as np
        self._rng = np.random.default_rng(42)
        self._dim = dim

    def embed(self, texts: List[str]) -> List[List[float]]:
        # Deterministic: same text → same vector (via hash seed)
        import numpy as np
        results = []
        for t in texts:
            seed = int(hashlib.md5(t.encode()).hexdigest()[:8], 16)
            rng = np.random.default_rng(seed)
            vec = rng.uniform(-0.5, 0.5, self._dim).tolist()
            results.append(vec)
        return results

    @property
    def dimension(self) -> int:
        return self._dim


class LlamaCppEmbedder(EmbedderBase):
    """Embedder via llama.cpp — requires llama-cpp-python."""

    def __init__(self, model_path: Optional[str] = None):
        try:
            from llama_cpp import Llama
        except ImportError:
            raise ImportError(
                "llama-cpp-python not installed. "
                "Install with: pip install llama-cpp-python"
            )
        if model_path:
            self._llm = Llama(model_path=model_path, embedding=True)
        else:
            # Default to mxbai-embed-large via HF
            self._llm = Llama.from_pretrained(
                repo_id="nomic-ai/mxbai-embed-large-v1",
                filename="ggml-model-q4_0.gguf",
                embedding=True,
                verbose=False,
            )
        self._dim = self._llm.embed_dim

    def embed(self, texts: List[str]) -> List[List[float]]:
        return [self._llm.create_embedding(t)["data"][0]["embedding"] for t in texts]

    @property
    def dimension(self) -> int:
        return self._dim


class OpenAICompatibleEmbedder(EmbedderBase):
    """Embedder via OpenAI-compatible API (Openference, Groq, etc.)."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.openference.com/v1",
        model: str = "nomic-ai/mxbai-embed-large-v1",
    ):
        try:
            from openai import OpenAI
        except ImportError:
            raise ImportError("openai package required: pip install openai")
        self._client = OpenAI(api_key=api_key, base_url=base_url)
        self._model = model

    def embed(self, texts: List[str]) -> List[List[float]]:
        resp = self._client.embeddings.create(input=texts, model=self._model)
        return [d.embedding for d in resp.data]

    @property
    def dimension(self) -> int:
        return 1024


def create_embedder(config: NeuralMindConfig) -> EmbedderBase:
    """Factory: creates the right embedder based on config."""
    if config.use_llama_cpp:
        return LlamaCppEmbedder()
    # Check if we have the openai package
    try:
        import openai
        # Try to use the existing API key from environment if available
        import os
        api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("OPENCODE_GO_API_KEY")
        if api_key:
            return OpenAICompatibleEmbedder(api_key=api_key)
    except ImportError:
        pass
    return DummyEmbedder(dim=config.embed_dim)
