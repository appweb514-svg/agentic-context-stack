"""Benchmark report generator — produces Markdown and HTML reports."""

import os
from typing import Dict, List
from .metrics import BenchmarkMetrics, MetricsAggregator


def generate_markdown_report(results: List[BenchmarkMetrics]) -> str:
    """Generate a Markdown report from benchmark results."""
    agg = MetricsAggregator()
    for r in results:
        agg.add(r)

    comparison = agg.compare()

    lines = [
        "# Agentic Context Stack — Benchmark Report",
        "",
        "## Configuration Comparison (averages)",
        "",
        "| Config | Time (s) | Input Tokens | Output Tokens | Compression Ratio | Savings % | "
        "Test Pass | Violations | Context Files |",
        "|--------|----------|--------------|---------------|-------------------|-----------|-----------|------------|---------------|",
    ]

    for config, avg in sorted(comparison.items()):
        lines.append(
            f"| {config} | {avg['total_time_s']:.1f} | "
            f"{avg['input_tokens']:.0f} | {avg['output_tokens']:.0f} | "
            f"{avg['compression_ratio']:.2f} | {avg['token_savings_pct']:.1f}% | "
            f"{avg['test_pass_rate']:.0%} | {avg['violations']:.1f} | "
            f"{avg['context_files']:.1f} |"
        )

    lines.extend([
        "",
        "## Scenario Details",
        "",
        "| Scenario | Config | Time (s) | Input Tok | Saved % | Violations | Test Pass |",
        "|----------|--------|----------|-----------|---------|------------|-----------|",
    ])

    for r in sorted(results, key=lambda r: (r.scenario_name, r.config_name)):
        lines.append(
            f"| {r.scenario_name} | {r.config_name} | "
            f"{r.total_time_s:.1f} | {r.input_tokens} | "
            f"{r.token_savings_pct:.1f}% | {r.violation_count} | "
            f"{r.test_pass_rate:.0%} |"
        )

    lines.extend([
        "",
        "## Key Findings",
        "",
    ])

    # Find best config by token savings
    if comparison:
        best_savings = max(comparison.items(), key=lambda x: x[1]["token_savings_pct"])
        lines.append(f"- **Best token savings**: {best_savings[0]} ({best_savings[1]['token_savings_pct']:.1f}%)")
        best_quality = max(comparison.items(), key=lambda x: x[1]["test_pass_rate"])
        lines.append(f"- **Best quality**: {best_quality[0]} ({best_quality[1]['test_pass_rate']:.0%} pass rate)")
        lines.append(f"- **Full stack (all 3 layers)**: "
                     f"{comparison.get('full', {}).get('token_savings_pct', 0):.1f}% token savings, "
                     f"{comparison.get('full', {}).get('violations', 0):.0f} avg violations")

    return "\n".join(lines)


def generate_html_report(results: List[BenchmarkMetrics], output_dir: str) -> str:
    """Generate an HTML report from benchmark results."""
    md = generate_markdown_report(results)

    # Simple HTML wrapper
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ACS Benchmark Report</title>
<style>
body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
       background: #0a0a0f; color: #e0e0e0; max-width: 1000px; margin: 0 auto; padding: 2rem; }}
h1 {{ color: #00f5d4; }}
h2 {{ color: #7b2ff7; border-bottom: 1px solid #1a1a2e; padding-bottom: 0.5rem; }}
table {{ border-collapse: collapse; width: 100%; margin: 1rem 0; }}
th, td {{ padding: 0.5rem 0.8rem; text-align: left; border-bottom: 1px solid #1a1a2e; }}
th {{ color: #8888aa; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.05em; }}
td {{ font-size: 0.9rem; }}
tr:hover {{ background: #12121e; }}
pre {{ background: #12121e; padding: 1rem; border-radius: 8px; overflow-x: auto; }}
</style>
</head>
<body>
<div class="container">
<pre>
{md}
</pre>
</div>
</body>
</html>"""

    path = os.path.join(output_dir, "report.html")
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(html)

    return f"HTML report: {path}"
