"""Tests for NeuralMind."""

import os
import sys
import tempfile
from pathlib import Path

# Add repo root
_REPO = Path(__file__).parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from neuralmind.core import NeuralMind
from neuralmind.config import NeuralMindConfig
from neuralmind.embedder import DummyEmbedder


def test_neuralmind_index_and_query():
    """Test basic indexing and querying."""
    with tempfile.TemporaryDirectory() as tmpdir:
        os.chdir(tmpdir)
        os.system("git init -q")
        os.system("git config user.email test@acs.dev && git config user.name test")

        Path(tmpdir + "/main.py").write_text(
            "import json\n\ndef load_config(path):\n"
            '    with open(path) as f:\n        return json.load(f)\n'
        )
        Path(tmpdir + "/utils.py").write_text(
            "def compute(a, b):\n    return a + b\n"
        )
        os.system("git add . && git commit -q -m 'initial'")

        config = NeuralMindConfig(repo_path=tmpdir, embed_dim=128)
        embedder = DummyEmbedder(dim=128)
        nm = NeuralMind(repo_path=tmpdir, config=config, embedder=embedder)

        count = nm.index_full()
        assert count > 0, f"Expected > 0 chunks, got {count}"

        results = nm.query("load configuration")
        assert len(results) > 0, "Expected at least 1 result"

        context = nm.format_context(results, max_files=2)
        assert "main.py" in context or "utils.py" in context
        assert "<neuralmind_context>" in context

        stats = nm.stats()
        assert stats["chunks"] > 0


def test_neuralmind_current_branch():
    """Test branch-aware indexing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        os.chdir(tmpdir)
        os.system("git init -q")
        os.system("git config user.email test@acs.dev && git config user.name test")

        Path(tmpdir + "/base.py").write_text("BASE = True\n")
        os.system("git add . && git commit -q -m 'base'")

        # Switch to feature branch
        os.system("git checkout -b feature -q")
        Path(tmpdir + "/feature.py").write_text("FEATURE = True\n")
        os.system("git add . && git commit -q -m 'feature'")

        config = NeuralMindConfig(repo_path=tmpdir, embed_dim=128)
        embedder = DummyEmbedder(dim=128)
        nm = NeuralMind(repo_path=tmpdir, config=config, embedder=embedder)

        count = nm.index_current()
        # Should index only feature.py (changed vs main)
        assert count > 0

        # Branch should be 'feature'
        assert nm.current_branch == "feature"


def test_neuralmind_empty_repo():
    """Test with an empty repo."""
    with tempfile.TemporaryDirectory() as tmpdir:
        os.chdir(tmpdir)
        os.system("git init -q")
        os.system("git config user.email test@acs.dev && git config user.name test")
        Path(tmpdir + "/README.md").write_text("# empty\n")
        os.system("git add . && git commit -q -m 'init'")

        config = NeuralMindConfig(repo_path=tmpdir, embed_dim=128)
        embedder = DummyEmbedder(dim=128)
        nm = NeuralMind(repo_path=tmpdir, config=config, embedder=embedder)

        # This should not crash
        nm.index_full()


if __name__ == "__main__":
    test_neuralmind_index_and_query()
    test_neuralmind_current_branch()
    test_neuralmind_empty_repo()
    print("All NeuralMind tests passed!")
