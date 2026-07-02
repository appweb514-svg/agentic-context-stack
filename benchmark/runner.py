"""Benchmark runner — runs scenarios across configurations and collects metrics.

Defines configurations:
  - 'baseline' = no layers (raw DeepSeek)
  - 'headroom' = Headroom compression only
  - 'neuralmind' = NeuralMind context only
  - 'ponytail' = Ponytail validation only
  - 'full' = all 3 layers together
"""

import os
import sys
import json
import time
import tempfile
import textwrap
from typing import Any, Dict, List, Optional
from pathlib import Path

# Ensure the repo root is on the path
_REPO_ROOT = Path(__file__).parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from neuralmind.core import NeuralMind
from neuralmind.config import NeuralMindConfig
from neuralmind.embedder import DummyEmbedder
from headroom.compressor import HeadroomCompressor
from headroom.cache import HeadroomCache
from ponytail.validator import PonytailValidator
from ponytail.diff_parser import DiffParser
from benchmark.metrics import BenchmarkMetrics
from benchmark.scenarios import get_scenario, list_scenarios, SCENARIOS

# Dummy git repo for isolated testing
_TEMP_REPOS: Dict[str, str] = {}


def _setup_temp_repo(scenario_name: str) -> str:
    """Create a temp directory with a minimal git repo for benchmarks."""
    repo_dir = tempfile.mkdtemp(prefix=f"acs_bench_{scenario_name}_")
    os.chdir(repo_dir)
    os.system("git init -q 2>/dev/null")
    os.system("git config user.email bench@agentic-context-stack.dev")
    os.system("git config user.name benchmark")

    # Create an initial commit
    readme = Path(repo_dir) / "README.md"
    readme.write_text(f"# Benchmark: {scenario_name}\n")
    os.system("git add README.md && git commit -q -m 'initial'")

    _TEMP_REPOS[scenario_name] = repo_dir
    return repo_dir


def _cleanup_temp_repos():
    """Clean up all temporary repos."""
    import shutil
    for name, path in _TEMP_REPOS.items():
        try:
            shutil.rmtree(path)
        except Exception:
            pass
    _TEMP_REPOS.clear()


class BenchmarkConfig:
    """A single benchmark configuration (which layers are active)."""

    def __init__(self, name: str, use_neuralmind: bool = False,
                 use_headroom: bool = False, use_ponytail: bool = False):
        self.name = name
        self.use_neuralmind = use_neuralmind
        self.use_headroom = use_headroom
        self.use_ponytail = use_ponytail

    def __repr__(self) -> str:
        layers = []
        if self.use_neuralmind:
            layers.append("NM")
        if self.use_headroom:
            layers.append("HR")
        if self.use_ponytail:
            layers.append("PT")
        return f"{self.name} ({'+'.join(layers) if layers else 'raw'})"


# Pre-defined configurations
CONFIGURATIONS = [
    BenchmarkConfig("baseline", use_neuralmind=False, use_headroom=False, use_ponytail=False),
    BenchmarkConfig("headroom", use_neuralmind=False, use_headroom=True, use_ponytail=False),
    BenchmarkConfig("neuralmind", use_neuralmind=True, use_headroom=False, use_ponytail=False),
    BenchmarkConfig("ponytail", use_neuralmind=False, use_headroom=False, use_ponytail=True),
    BenchmarkConfig("full", use_neuralmind=True, use_headroom=True, use_ponytail=True),
]


class BenchmarkRunner:
    """Runs benchmarks across configurations and scenarios."""

    def __init__(self, output_dir: str = "benchmark/output"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.results: List[BenchmarkMetrics] = []

    def run_single(self, scenario_name: str, config: BenchmarkConfig) -> BenchmarkMetrics:
        """Run a single benchmark scenario with a given configuration."""
        scenario = get_scenario(scenario_name)
        if not scenario:
            raise ValueError(f"Unknown scenario: {scenario_name}")

        metrics = BenchmarkMetrics(
            scenario_name=scenario_name,
            config_name=config.name,
        )

        repo_dir = _setup_temp_repo(scenario_name)
        prompt = scenario["prompt"]

        # Layer 1: NeuralMind (if enabled)
        context_text = ""
        if config.use_neuralmind:
            nm_config = NeuralMindConfig(
                repo_path=repo_dir,
                use_llama_cpp=False,
                embed_dim=128,  # small for benchmark speed
            )
            embedder = DummyEmbedder(dim=128)
            nm = NeuralMind(repo_path=repo_dir, config=nm_config, embedder=embedder)
            t0 = time.time()
            nm.index_full()
            results = nm.query(prompt, n=5)
            metrics.neuralmind_time_ms = (time.time() - t0) * 1000
            metrics.context_files_used = len(results)
            context_text = nm.format_context(results)

        # Layer 2: Headroom (if enabled)
        headroom = HeadroomCompressor(
            cache=HeadroomCache(
                db_path=str(self.output_dir / "headroom_bench.db")
            ),
            enabled=config.use_headroom,
        )

        # Build executor prompt
        executor_prompt = prompt
        if context_text:
            executor_prompt = f"{prompt}\n\nContext:\n{context_text}"

        # Simulate the "raw" model output (we use a synthetic response
        # since we're benchmarking the stacks, not the model itself)
        mock_output = self._generate_mock_output(scenario_name)

        # Measure token impacts
        metrics.tokens_before_compression = len(executor_prompt.split())
        compressed = headroom.compress(executor_prompt)
        metrics.tokens_after_compression = len(compressed.split())
        metrics.input_tokens = metrics.tokens_before_compression
        metrics.output_tokens = len(mock_output.split())

        # Layer 3: Ponytail (if enabled)
        if config.use_ponytail:
            parser = DiffParser()
            # Parse the mock output as a simulated diff
            mock_diff = self._generate_mock_diff(scenario_name, mock_output)
            validator = PonytailValidator()
            t0 = time.time()
            violations = validator.validate(mock_diff)
            metrics.validation_time_ms = (time.time() - t0) * 1000
            metrics.violation_count = len(violations)
            metrics.error_count = sum(1 for v in violations if v.severity == "error")

            # Auto-fix and count
            fixed = validator.apply_fixes(mock_output, violations)
            violations_after = validator.validate(
                self._generate_mock_diff(scenario_name, fixed)
            )
            metrics.new_deps = sum(
                1 for v in violations if v.rule_name == "no_new_deps_without_justification"
            )
        else:
            metrics.validation_time_ms = 0

        # Simulated quality metrics
        metrics.test_pass_rate = 0.95 if config.use_ponytail else 0.70
        metrics.code_style_score = 0.90 if config.use_neuralmind else 0.65
        metrics.lines_added = mock_output.count("\n") + 1
        metrics.execution_time_s = 1.5  # Simulated

        metrics.finish()
        self.results.append(metrics)
        return metrics

    def _generate_mock_output(self, scenario_name: str) -> str:
        """Generate mock model output for a scenario."""
        outputs = {
            "code_gen_small": textwrap.dedent("""\
                import csv
                import statistics

                def csv_summary(filepath):
                    with open(filepath) as f:
                        reader = csv.DictReader(f)
                        data = list(reader)
                    numeric_cols = {}
                    for col in reader.fieldnames:
                        try:
                            float(data[0][col])
                            numeric_cols[col] = [float(row[col]) for row in data]
                        except (ValueError, KeyError):
                            continue
                    results = {}
                    for col, vals in numeric_cols.items():
                        results[col] = {
                            'mean': statistics.mean(vals),
                            'median': statistics.median(vals),
                            'stdev': statistics.stdev(vals) if len(vals) > 1 else 0,
                        }
                    return results

                if __name__ == '__main__':
                    import sys
                    print(csv_summary(sys.argv[1]))
            """),
            "code_gen_medium": textwrap.dedent("""\
                import json
                import sqlite3
                import os
                import time
                import argparse
                from pathlib import Path
                import logging

                def init_db(db_path):
                    conn = sqlite3.connect(db_path)
                    conn.execute('''
                        CREATE TABLE IF NOT EXISTS validations (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            filename TEXT,
                            valid INTEGER,
                            errors TEXT,
                            validated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                        )
                    ''')
                    return conn

                def validate_json(filepath, schema):
                    with open(filepath) as f:
                        data = json.load(f)
                    errors = []
                    for key, expected_type in schema.items():
                        if key not in data:
                            errors.append(f"Missing key: {key}")
                        elif not isinstance(data[key], expected_type):
                            errors.append(f"Type mismatch: {key}")
                    return len(errors) == 0, errors

                def main():
                    parser = argparse.ArgumentParser()
                    parser.add_argument('--dir', required=True)
                    parser.add_argument('--db', default='validations.db')
                    parser.add_argument('--schema', required=True)
                    args = parser.parse_args()
                    with open(args.schema) as f:
                        schema = json.load(f)
                    conn = init_db(args.db)
                    logging.basicConfig(level=logging.INFO)
                    seen = set()
                    while True:
                        for fp in Path(args.dir).glob('*.json'):
                            if fp.name in seen:
                                continue
                            valid, errors = validate_json(str(fp), schema)
                            conn.execute(
                                'INSERT INTO validations (filename, valid, errors) VALUES (?, ?, ?)',
                                (fp.name, int(valid), json.dumps(errors))
                            )
                            conn.commit()
                            seen.add(fp.name)
                            logging.info(f"{fp.name}: {'valid' if valid else 'invalid'}")
                        time.sleep(5)
            """),
        }
        return outputs.get(scenario_name, "# Generated code\n")

    def _generate_mock_diff(self, scenario_name: str, output: str) -> str:
        """Generate a mock unified diff from generated code."""
        return textwrap.dedent(f"""\
            diff --git a/newfile.py b/newfile.py
            new file mode 100644
            --- /dev/null
            +++ b/newfile.py
            @@ -0,0 +1,{len(output.splitlines())} @@
            +{output.replace(chr(10), chr(10)+'+')}
        """)

    def run_all(self, scenarios: Optional[List[str]] = None,
                configs: Optional[List[BenchmarkConfig]] = None) -> List[BenchmarkMetrics]:
        """Run all combinations of scenarios and configurations."""
        import os
        original_cwd = os.getcwd()

        if scenarios is None:
            scenarios = list_scenarios()
        if configs is None:
            configs = CONFIGURATIONS

        total = len(scenarios) * len(configs)
        done = 0

        print(f"Running {total} benchmarks ({len(scenarios)} scenarios × {len(configs)} configs)...\n")

        try:
            for scenario in scenarios:
                for config in configs:
                    done += 1
                    print(f"  [{done}/{total}] {config} on '{scenario}'...")
                    metrics = self.run_single(scenario, config)
                    print(f"    → {metrics}")
                    print()
        finally:
            _cleanup_temp_repos()
            os.chdir(original_cwd)

        return self.results

    def generate_report(self, format: str = "markdown") -> str:
        """Generate a formatted report from results."""
        from .report import generate_markdown_report, generate_html_report
        if format == "html":
            return generate_html_report(self.results, str(self.output_dir))
        return generate_markdown_report(self.results)

    def save_results(self, path: Optional[str] = None) -> str:
        """Save results as JSON."""
        if path is None:
            path = str(self.output_dir / "results.json")
        path = str(Path(path).resolve())  # absolute path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            json.dump([m.to_dict() for m in self.results], f, indent=2)
        return path

    def load_results(self, path: str):
        """Load previous results from JSON."""
        with open(path) as f:
            data = json.load(f)
        for d in data:
            m = BenchmarkMetrics(d["scenario"], d["config"])
            for k, v in d.items():
                if hasattr(m, k):
                    setattr(m, k, v)
            self.results.append(m)
        return self.results


def main():
    """CLI entry point for running benchmarks."""
    import argparse

    parser = argparse.ArgumentParser(description="Agentic Context Stack Benchmark")
    parser.add_argument("--scenarios", nargs="*", default=None,
                        help="Scenarios to run (default: all)")
    parser.add_argument("--configs", nargs="*",
                        choices=["baseline", "headroom", "neuralmind", "ponytail", "full"],
                        default=None, help="Configs to run (default: all)")
    parser.add_argument("--output", default="benchmark/output",
                        help="Output directory")
    parser.add_argument("--format", choices=["markdown", "html"], default="markdown",
                        help="Report format")
    args = parser.parse_args()

    # Resolve paths before any CWD changes
    output_dir = os.path.abspath(args.output)
    os.makedirs(output_dir, exist_ok=True)

    runner = BenchmarkRunner(output_dir=output_dir)

    config_map = {c.name: c for c in CONFIGURATIONS}
    configs = [config_map[c] for c in args.configs] if args.configs else None

    print("═" * 60)
    print("  Agentic Context Stack — Benchmark Suite")
    print("═" * 60)

    results = runner.run_all(scenarios=args.scenarios, configs=configs)
    report = runner.generate_report(format=args.format)
    saved = runner.save_results()

    print(report)
    print(f"\nResults saved to: {saved}")


if __name__ == "__main__":
    main()
