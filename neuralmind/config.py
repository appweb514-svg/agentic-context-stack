"""NeuralMind configuration."""
from typing import Optional


class NeuralMindConfig:
    """Configuration for NeuralMind.

    Fields can be set as constructor kwargs or via NEURALMIND_* env vars.
    """
    repo_path: str = "."
    index_path: str = ".neuralmind"
    embed_model: str = "mxbai-embed-large"
    embed_dim: int = 1024
    use_llama_cpp: bool = False
    chunk_size: int = 512
    chunk_overlap: int = 64
    branch_boost: float = 2.0
    max_results: int = 10
    auto_index_on_commit: bool = True

    def __init__(self, **kwargs):
        import os
        # Apply env vars
        for field in [
            "repo_path", "index_path", "embed_model", "embed_dim",
            "use_llama_cpp", "chunk_size", "chunk_overlap",
            "branch_boost", "max_results", "auto_index_on_commit",
        ]:
            env_val = os.environ.get(f"NEURALMIND_{field.upper()}")
            if env_val is not None and hasattr(self, field):
                current = getattr(self, field)
                if isinstance(current, bool):
                    setattr(self, field, env_val.lower() in ("1", "true", "yes"))
                elif isinstance(current, int):
                    setattr(self, field, int(env_val))
                elif isinstance(current, float):
                    setattr(self, field, float(env_val))
                else:
                    setattr(self, field, env_val)
        # Apply explicit kwargs (override env)
        for k, v in kwargs.items():
            if hasattr(self, k):
                setattr(self, k, v)
