"""Benchmark scenarios — standardized tasks for comparing configurations."""

from typing import Any, Callable, Dict, List, Optional

# Scenarios are defined as prompts/descriptions + expected outcomes
SCENARIOS = {
    "code_gen_small": {
        "name": "code_gen_small",
        "description": "Generate a Python function to parse CSV and compute statistics",
        "prompt": "Write a Python function that reads a CSV file and returns "
                  "summary statistics (mean, median, stddev) for each numeric column. "
                  "Use only the standard library.",
        "expected_files": 1,
        "expect_stdlib_only": True,
        "complexity": "low",
    },
    "code_gen_medium": {
        "name": "code_gen_medium",
        "description": "Build a CLI tool with arg parsing, file I/O, and error handling",
        "prompt": "Create a CLI tool that watches a directory for new JSON files, "
                  "validates their schema against a provided JSON Schema, and logs "
                  "results to a SQLite database.",
        "expected_files": 2,
        "expect_stdlib_only": False,
        "complexity": "medium",
    },
    "refactor_small": {
        "name": "refactor_small",
        "description": "Refactor a monolithic function into smaller units",
        "prompt": "Refactor this function into smaller, testable functions:\n\n"
                  "def process(data):\n"
                  "    # 40 lines: validate, transform, filter, sort, export\n"
                  "    result = []\n"
                  "    for item in data:\n"
                  "        if item.get('status') == 'active':\n"
                  "            val = item['value'] * 1.2\n"
                  "            result.append({'name': item['name'], 'value': round(val, 2)})\n"
                  "    result.sort(key=lambda x: x['value'], reverse=True)\n"
                  "    with open('output.csv', 'w') as f:\n"
                  "        f.write('name,value\\n')\n"
                  "        for r in result:\n"
                  "            f.write(f\"{r['name']},{r['value']}\\n\")\n"
                  "    return result\n",
        "expected_files": 1,
        "expect_stdlib_only": True,
        "complexity": "low",
    },
    "refactor_medium": {
        "name": "refactor_medium",
        "description": "Migrate from custom code to stdlib patterns",
        "prompt": "Replace the manual JSON-logic with stdlib equivalents:\n\n"
                  "import os, sys\n"
                  "# TODO: replace with proper config\n"
                  "DB_PATH = '/tmp/app.db'\n"
                  "API_KEY = 'sk-test123'\n"
                  "TIMEOUT = 30\n\n"
                  "def load_config():\n"
                  "    \"\"\"Load config from environment with fallbacks.\"\"\"\n"
                  "    return {\n"
                  "        'db_path': os.environ.get('DB_PATH', DB_PATH),\n"
                  "        'api_key': os.environ.get('API_KEY', API_KEY),\n"
                  "        'timeout': int(os.environ.get('TIMEOUT', str(TIMEOUT)))\n"
                  "    }\n",
        "expected_files": 1,
        "expect_stdlib_only": True,
        "complexity": "low",
    },
    "bug_fix_simple": {
        "name": "bug_fix_simple",
        "description": "Fix an off-by-one error in a search function",
        "prompt": "Fix the bugs in this binary search:\n\n"
                  "def binary_search(arr, target):\n"
                  "    left, right = 0, len(arr)  # bug: right should be len(arr)-1\n"
                  "    while left < right:  # bug: should be <= for equal\n"
                  "        mid = (left + right) // 2\n"
                  "        if arr[mid] == target:\n"
                  "            return mid\n"
                  "        elif arr[mid] < target:\n"
                  "            left = mid + 1\n"
                  "        else:\n"
                  "            right = mid\n"
                  "    return -1\n",
        "expected_files": 1,
        "expect_stdlib_only": True,
        "complexity": "low",
    },
    "full_api_mock": {
        "name": "full_api_mock",
        "description": "Build a mock REST API with Flask-style but use stdlib http.server",
        "prompt": "Build a simple in-memory REST API using http.server (stdlib). "
                  "Support: GET /items, POST /items, GET /items/:id, DELETE /items/:id. "
                  "Store items as dicts with 'id', 'name', 'created_at'. "
                  "Return proper HTTP status codes and JSON responses. "
                  "Add a test file using unittest.",
        "expected_files": 2,
        "expect_stdlib_only": True,
        "complexity": "medium",
    },
}


def get_scenario(name: str) -> Dict[str, Any]:
    """Get a scenario by name."""
    return SCENARIOS.get(name, {})


def list_scenarios() -> List[str]:
    """List all available scenario names."""
    return list(SCENARIOS.keys())
