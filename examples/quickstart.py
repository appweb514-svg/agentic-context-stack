"""Quickstart example — demonstrates all 3 layers and the orchestrator."""

import os
import sys
import tempfile
from pathlib import Path

# Add repo root to path
_REPO = Path(__file__).parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from neuralmind.core import NeuralMind
from neuralmind.config import NeuralMindConfig
from neuralmind.embedder import DummyEmbedder
from headroom.compressor import HeadroomCompressor
from headroom.cache import HeadroomCache
from ponytail.validator import PonytailValidator
from ponytail.diff_parser import DiffParser


def demo_neuralmind():
    """Demo NeuralMind indexing and querying."""
    print("=" * 50)
    print("1. NeuralMind — Semantic Memory")
    print("=" * 50)

    with tempfile.TemporaryDirectory() as tmpdir:
        # Init a dummy git repo
        os.chdir(tmpdir)
        os.system("git init -q")
        os.system("git config user.email demo@acs.dev && git config user.name demo")
        Path(tmpdir + "/main.py").write_text(
            "import json\n\ndef load_config(path):\n"
            '    with open(path) as f:\n        return json.load(f)\n'
        )
        Path(tmpdir + "/utils.py").write_text(
            "import os\n\ndef get_env(key, default=None):\n"
            '    return os.environ.get(key, default)\n'
        )
        os.system("git add . && git commit -q -m 'initial'")

        # Create index
        config = NeuralMindConfig(repo_path=tmpdir, embed_dim=128)
        embedder = DummyEmbedder(dim=128)
        nm = NeuralMind(repo_path=tmpdir, config=config, embedder=embedder)
        nm.index_full()

        # Query
        results = nm.query("load configuration from files")
        print(f"  Query results: {len(results)} files")
        for r in results:
            print(f"    - {r.file_path}  (score: {r.score:.2f})")
        print(f"  Context block:\n{nm.format_context(results, max_files=3)}\n")


def demo_headroom():
    """Demo Headroom compression and decompression."""
    print("=" * 50)
    print("2. Headroom — Reversible Compression")
    print("=" * 50)

    hc = HeadroomCompressor(cache=HeadroomCache(":memory:"))

    # Build log (should match build_log pattern)
    build_log = "\n".join([
        "[ 50%] Building CXX object src/CMakeLists.txt",
        "[ 55%] Linking CXX executable test_runner",
        "[ 60%] Generating reports...",
        "warning: unused variable 'count' [-Wunused-variable]",
        "    int count = 0;",
        "        ^",
        "1 warning generated.",
        "[100%] Build complete",
        "",
        "━━━ Build finished (2.3s) ━━━",
        "3 targets, 1 warning, 0 errors",
    ])
    compressed = hc.compress(build_log)
    print(f"  Original: {len(build_log)} chars → {len(compressed)} chars")
    print(f"  Compressed:\n{compressed}\n")

    # Extract chunk ID and decompress
    chunk_id = "hr_" + __import__("hashlib").sha256(build_log.encode()).hexdigest()[:12]
    cache_chunk_id = compressed.split("[")[-1].split("]")[0].split()[-1].replace("tok,", "")
    # The chunk_id is in the comment
    print(f"  Cache entries: {hc.cache.stats()['total_chunks']}")

    # Test with JSON blob
    json_blob = '{"users": [{"id": 1, "name": "Alice"}, {"id": 2, "name": "Bob"}, ' * 20
    json_blob += ']}'
    compressed_json = hc.compress(json_blob)
    print(f"  JSON: {len(json_blob)} chars → {len(compressed_json)} chars\n")


def demo_ponytail():
    """Demo Ponytail diff validation."""
    print("=" * 50)
    print("3. Ponytail — Generation Constraints")
    print("=" * 50)

    # A diff that violates rules (new dep without justification, new util file)
    bad_diff = """diff --git a/util_helper.py b/util_helper.py
new file mode 100644
--- /dev/null
+++ b/util_helper.py
@@ -0,0 +1,5 @@
+import requests
+import json
+
+def fetch_data(url):
+    return requests.get(url).json()
"""

    validator = PonytailValidator()
    violations = validator.validate(bad_diff)

    print(f"  Violations found: {len(violations)}")
    for v in violations:
        print(f"    {v}")
    print(f"  Has blocking errors: {validator.has_errors(violations)}")
    print(f"\n  Report:\n{validator.format_report(violations)}\n")


def demo_workflow():
    """Simulate the full GLM 5.2 → DeepSeek workflow."""
    print("=" * 50)
    print("4. Full Workflow Simulation")
    print("=" * 50)

    from orchestrator.core import AgenticContextStack
    from neuralmind.embedder import DummyEmbedder

    with tempfile.TemporaryDirectory() as tmpdir:
        os.chdir(tmpdir)
        os.system("git init -q")
        os.system("git config user.email demo@acs.dev && git config user.name demo")
        Path(tmpdir + "/auth.py").write_text(
            "import os\n\ndef check_token(token):\n"
            '    return token == os.environ.get("API_TOKEN")\n'
        )
        Path(tmpdir + "/models.py").write_text(
            "from pydantic import BaseModel\n\n"
            "class User(BaseModel):\n"
            "    id: int\n    name: str\n    role: str = 'user'\n"
        )
        os.system("git add . && git commit -q -m 'initial'")

        acs = AgenticContextStack(repo_path=tmpdir)
        # Override embedder for demo
        acs.neuralmind.embedder = DummyEmbedder(dim=128)
        acs.index_codebase()

        plan = acs.plan_phase("add rate limiting middleware")
        print(f"  Plan ready:")
        print(f"    Context files: {len(plan['context_files'])}")
        print(f"    Ponytail rules injected: {len(plan['ponytail_constraints']) > 0}")

        compressed = acs.compress_for_execution(plan)
        print(f"    Compressed for DeepSeek: {len(compressed)} chars")

    print(f"\n  Workflow stats:\n{acs.get_summary()}")


if __name__ == "__main__":
    demo_neuralmind()
    demo_headroom()
    demo_ponytail()
    demo_workflow()
    print("=" * 50)
    print("Demo complete!")
    print("=" * 50)
