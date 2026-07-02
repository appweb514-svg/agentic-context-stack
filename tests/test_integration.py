"""Integration tests for the full Agentic Context Stack."""

import os
import sys
import tempfile
from pathlib import Path

_REPO = Path(__file__).parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from orchestrator.core import AgenticContextStack
from neuralmind.embedder import DummyEmbedder


def test_full_workflow():
    """Test the complete orchestrator pipeline."""
    with tempfile.TemporaryDirectory() as tmpdir:
        os.chdir(tmpdir)
        os.system("git init -q")
        os.system("git config user.email test@acs.dev && git config user.name test")

        # Create sample files
        Path(tmpdir + "/config.py").write_text(
            "import os\n"
            "def load():\n"
            '    return {"env": os.environ.get("ENV", "dev")}\n'
        )
        Path(tmpdir + "/api.py").write_text(
            "from config import load\n"
            "def handler(request):\n"
            "    cfg = load()\n"
            '    return {"status": "ok", "env": cfg["env"]}\n'
        )
        os.system("git add . && git commit -q -m 'initial'")

        # Create a dummy branch change
        os.system("git checkout -b add-metrics -q")
        Path(tmpdir + "/metrics.py").write_text(
            "import time\n"
            "_counts = {}\n"
            "def inc(metric):\n"
            '    _counts[metric] = _counts.get(metric, 0) + 1\n'
            "def dump():\n"
            "    return dict(_counts)\n"
        )
        os.system("git add . && git commit -q -m 'add metrics'")

        # Initialize the stack with dummy embedder
        acs = AgenticContextStack(repo_path=tmpdir)
        acs.neuralmind.embedder = DummyEmbedder(dim=128)

        # Phase 1: Index
        count = acs.index_codebase()
        print(f"  Indexed {count} chunks")
        assert count > 0

        # Phase 2: Plan
        plan = acs.plan_phase("add a rate limiter to the API handler")
        assert len(plan["context_files"]) > 0
        assert "Ponytail" in plan.get("ponytail_constraints", "")

        # Phase 3: Compress
        compressed = acs.compress_for_execution(plan)
        assert len(compressed) > 0

        # Phase 4: Validate a mock diff
        mock_diff = """diff --git a/api.py b/api.py
--- a/api.py
+++ b/api.py
@@ -1,4 +1,5 @@
 from config import load
+from collections import defaultdict

 def handler(request):
     cfg = load()
+    return {"rate": "limited"}
"""
        result = acs.validate_phase(mock_diff)
        assert "violations" in result
        assert isinstance(result["has_errors"], bool)

        # Summary
        summary = acs.get_summary()
        print(f"  Summary:\n{summary}")
        assert "NeuralMind" in summary
        assert "Headroom" in summary
        assert "Ponytail" in summary


if __name__ == "__main__":
    test_full_workflow()
    print("\n✅ All integration tests passed!")
