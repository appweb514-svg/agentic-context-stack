---
name: agentic-context-stack
description: "Use when optimizing coding workflows with NeuralMind + Headroom + Ponytail. Route planning to GLM 5.2, execution to DeepSeek V4 Flash, with 3-layer context optimization for 60-95% token reduction."
version: 0.1.0
author: Gildas
license: MIT
metadata:
  hermes:
    tags: [coding, optimization, context, compression, neuralmind, headroom, ponytail]
    related_skills: [gpt55-deepseek-code-workflow, multi-agent-workflow]
---

# Agentic Context Stack — 3-Layer Workflow Optimization

## Overview

Binds **NeuralMind** (semantic memory), **Headroom** (reversible compression), and **Ponytail** (generation constraints) into the GLM 5.2 (frontier) → DeepSeek V4 Flash (execution) workflow.

Target: 60-95% token reduction on tool-heavy traces with **better** output quality (fewer unnecessary abstractions, fewer new deps, cleaner diffs).

## When to Use

- Complex coding tasks in large monorepos
- Multi-agent workflows with heavy tool output (build logs, test output, RAG)
- Cost-sensitive sessions where every token counts
- Code reviews where unnecessary abstractions are a recurring problem
- Any `/code` or `/codemini` invocation where you want the optimized pipeline

Do NOT use for:
- Simple Q&A or reading files (overhead not justified)
- First-run on a repo — the codebase must be indexed first
- Debug sessions where raw tool output is critical (defer decompression)

## Architecture

```
┌──────────────────────────────────────────────────────┐
│                    GLM 5.2 (Frontier)                  │
│  Plan  →  Review  →  Escalate  →  Approve/Reject      │
└──────────┬──────────────────────────────┬─────────────┘
           │ 1. plan + query              │ 5. review diff
           ▼                              ▲
┌──────────────────────────────────────────────────────┐
│                 Orchestrator (Middleware)              │
│                                                       │
│  ┌──────────┐    ┌──────────┐    ┌────────────────┐  │
│  │ NeuralMind│    │ Headroom │    │  Ponytail      │  │
│  │ context   │    │ compress │    │  validate      │  │
│  │ retrieval │    │ 60-95%   │    │  + auto-fix    │  │
│  └──────────┘    └──────────┘    └────────────────┘  │
└──────────────────────┬───────────────────────────────┘
                       │ 2. compressed context
                       ▼
┌──────────────────────────────────────────────────────┐
│               DeepSeek V4 Flash (Execution)            │
│  3. Write code  →  4. Test  →  Iterate                │
└──────────────────────────────────────────────────────┘
```

## Quick Start

### 1. Index the codebase
```bash
cd /path/to/your/repo
python3 -c "
from neuralmind.core import NeuralMind
nm = NeuralMind()
nm.index_full()
print('Indexed:', nm.stats())
"
```

### 2. Integrated pipeline (from Hermes)
```python
from orchestrator.core import AgenticContextStack

acs = AgenticContextStack(repo_path=".")
plan = acs.plan_phase("add rate limiting to the auth middleware")
compressed = acs.compress_for_execution(plan)
# → send compressed to DeepSeek V4 Flash
# → receive diff
result = acs.validate_phase(diff)
print(result["report"])
```

### 3. Standalone Headroom compression
```python
from headroom.compressor import HeadroomCompressor
hc = HeadroomCompressor()
compressed = hc.compress(large_build_log)
original = hc.decompress("hr_abc123")  # on demand
```

### 4. Standalone Ponytail validation
```python
from ponytail.validator import PonytailValidator
pv = PonytailValidator()
violations = pv.validate(git_diff_output)
print(pv.format_report(violations))
```

## Layer Details

### NeuralMind — Semantic Persistent Memory
- Git-aware: indexes only the current branch's changes
- Branch isolation: experiments don't pollute main's memory
- Auto-indexing on commit (via git hook or cron)
- Embedding: llama.cpp local (`mxbai-embed-large`) or OpenAI-compatible API
- Query boosting: current-branch results weighted 2x

### Headroom — Reversible Compression Proxy
- **7 patterns**: build logs, test output, JSON blobs, stacktraces, RAG results, package installs, linter output
- **Preserves structure**: first N lines + key metrics + last N lines
- **Reversible**: SQLite cache maps chunk_id → original content
- **Decompression on demand**: model sends `HEADROOM_GET:hr_xxx` → gets the original
- Typical results: 60-95% reduction on log-heavy traces

### Ponytail — Senior-Lazy Constraints
- 10 built-in rules, from "no_new_deps_without_justification" to "existing_tool_first"
- Rules are **checkable** (not just prompts): the validator actually parses diffs
- Auto-fix: stdlib replacements and dead import removal
- Compact system-prompt encoding via `get_constraints_prompt()`

## Hermes Integration

### As a skill (skill_manage)
```bash
# The skill is auto-loaded from hermes/skills/agentic-context-stack/
# Load it manually:
hermes skill load agentic-context-stack
```

### As a plugin (Headroom middleware)
Add to `~/.hermes/config.yaml`:
```yaml
plugins:
  headroom:
    path: ~/agentic-context-stack/hermes/plugins/headroom
    enabled: true
    config:
      cache_path: ~/.cache/headroom/db.sqlite
      auto_decompress: true
```

### In your /code workflow
Modify the `/code` bundle to inject the stack:
```bash
# Before: GLM 5.2 plan → DeepSeek execute → GLM 5.2 review
# After: GLM 5.2 plan + NeuralMind → Headroom(DeepSeek execute) →
#        Ponytail validate → GLM 5.2 review + Headroom(review context)
```

## Benchmarking

```bash
cd ~/agentic-context-stack
pip install -e ".[full]"
python3 -m benchmark.runner --format html
```

This runs all 5 configurations (baseline, headroom, neuralmind, ponytail, full)
across 6 scenarios and generates a comparison report.

## Common Pitfalls

### 1. Not indexing before querying
NeuralMind returns empty results if the codebase hasn't been indexed.
Run `index_full()` once after cloning, then `index_current()` on each branch switch.

### 2. Headroom over-compression
Very short content (<100 chars) is left untouched. Increase `min_content_length`
if you find brief error messages being compressed away.

### 3. Ponytail false positives
The import checker doesn't know about all stdlib modules. If a legit stdlib
import triggers a warning, add it to `sys_stdlibs()` in `rules_engine.py`.

### 4. Decompression not wired up
If the model generates `HEADROOM_GET:...` but the plugin isn't active,
the marker stays in the output. Make sure `auto_decompress: true` is set
in the Headroom plugin config.

## Verification Checklist

- [ ] Codebase indexed (`neuralmind.stats()` shows chunks > 0)
- [ ] Headroom plugin loaded and `pre_model_call` fires
- [ ] Ponytail validator runs on generated diffs
- [ ] Benchmark produces comparison: full stack vs baseline
- [ ] No regression in output quality (test pass rate within 5% of baseline)

References: `references/benchmark-results.md`
