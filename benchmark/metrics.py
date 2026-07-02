"""Benchmark metrics — token counting, timing, and quality heuristics."""

import re
import time
from typing import Any, Dict, List, Optional


def rough_tokens(text: str) -> int:
    """Rough token estimate (words / 0.75)."""
    words = len(text.split())
    return int(words / 0.75)


class BenchmarkMetrics:
    """Collects metrics for a single benchmark run."""

    def __init__(self, scenario_name: str = "", config_name: str = ""):
        self.scenario_name = scenario_name
        self.config_name = config_name
        self.start_time = time.time()
        self.end_time: Optional[float] = None

        # Token metrics
        self.input_tokens = 0
        self.output_tokens = 0
        self.input_tokens_saved = 0  # from Headroom compression
        self.tokens_before_compression = 0
        self.tokens_after_compression = 0

        # Timing
        self.neuralmind_time_ms = 0.0
        self.execution_time_s = 0.0
        self.validation_time_ms = 0.0

        # Quality (set after execution)
        self.test_pass_rate = 0.0       # 0.0 - 1.0
        self.code_style_score = 0.0     # 0.0 - 1.0
        self.violation_count = 0
        self.error_count = 0
        self.lines_added = 0
        self.lines_removed = 0
        self.new_deps = 0
        self.unnecessary_abstractions = 0

        # NeuralMind
        self.context_files_used = 0

    def finish(self):
        self.end_time = time.time()

    @property
    def total_time_s(self) -> float:
        return (self.end_time or time.time()) - self.start_time

    @property
    def compression_ratio(self) -> float:
        if self.tokens_before_compression == 0:
            return 1.0
        return self.tokens_after_compression / self.tokens_before_compression

    @property
    def token_savings_pct(self) -> float:
        return (1 - self.compression_ratio) * 100

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scenario": self.scenario_name,
            "config": self.config_name,
            "total_time_s": round(self.total_time_s, 2),
            "execution_time_s": round(self.execution_time_s, 2),
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "tokens_before_compression": self.tokens_before_compression,
            "tokens_after_compression": self.tokens_after_compression,
            "compression_ratio": round(self.compression_ratio, 3),
            "token_savings_pct": round(self.token_savings_pct, 1),
            "test_pass_rate": round(self.test_pass_rate, 2),
            "code_style_score": round(self.code_style_score, 2),
            "violations": self.violation_count,
            "errors": self.error_count,
            "lines_added": self.lines_added,
            "lines_removed": self.lines_removed,
            "new_deps": self.new_deps,
            "unnecessary_abstractions": self.unnecessary_abstractions,
            "context_files": self.context_files_used,
            "neuralmind_time_ms": round(self.neuralmind_time_ms, 1),
            "validation_time_ms": round(self.validation_time_ms, 1),
        }

    def __repr__(self) -> str:
        d = self.to_dict()
        return (
            f"[{d['config']}] {d['scenario']}: "
            f"{d['total_time_s']}s | "
            f"{d['input_tokens']}→{d['output_tokens']}tok | "
            f"saved {d['token_savings_pct']}% | "
            f"violations {d['violations']} | "
            f"pass_rate {d['test_pass_rate']}"
        )


class MetricsAggregator:
    """Aggregates multiple benchmark runs for comparison."""

    def __init__(self):
        self.runs: List[BenchmarkMetrics] = []

    def add(self, metrics: BenchmarkMetrics):
        self.runs.append(metrics)

    def by_config(self) -> Dict[str, List[BenchmarkMetrics]]:
        groups: Dict[str, List[BenchmarkMetrics]] = {}
        for m in self.runs:
            groups.setdefault(m.config_name, []).append(m)
        return groups

    def compare(self) -> Dict[str, Dict[str, float]]:
        """Compare averages across configurations."""
        summary = {}
        for config, runs in self.by_config().items():
            n = len(runs)
            if n == 0:
                continue
            avg = {
                "total_time_s": sum(r.total_time_s for r in runs) / n,
                "input_tokens": sum(r.input_tokens for r in runs) / n,
                "output_tokens": sum(r.output_tokens for r in runs) / n,
                "compression_ratio": sum(r.compression_ratio for r in runs) / n,
                "token_savings_pct": sum(r.token_savings_pct for r in runs) / n,
                "test_pass_rate": sum(r.test_pass_rate for r in runs) / n,
                "violations": sum(r.violation_count for r in runs) / n,
                "context_files": sum(r.context_files_used for r in runs) / n,
                "neuralmind_time_ms": sum(r.neuralmind_time_ms for r in runs) / n,
            }
            summary[config] = avg
        return summary

    def best_config(self, metric: str = "token_savings_pct") -> str:
        """Find the configuration that maximizes a metric."""
        best_val = float("-inf")
        best_name = ""
        for config, runs in self.by_config().items():
            avg_val = sum(getattr(r, metric, 0) for r in runs) / len(runs)
            if avg_val > best_val:
                best_val = avg_val
                best_name = config
        return best_name
