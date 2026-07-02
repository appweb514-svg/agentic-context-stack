"""Tests for Ponytail."""

import os
import sys
from pathlib import Path

_REPO = Path(__file__).parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from ponytail.validator import PonytailValidator
from ponytail.diff_parser import DiffParser
from ponytail.fixer import AutoFixer
from ponytail.constants import REPLACEMENT_MAP


def test_diff_parser():
    """Test parsing unified diffs."""
    parser = DiffParser()
    diff = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,3 +1,4 @@
 import os
+import json

 def hello():
+    return 'world'
"""
    files = parser.parse(diff)
    assert len(files) == 1
    assert files[0].new_path == "app.py"
    hunk = files[0].hunks[0]
    added = [c for p, c in hunk.lines if p == "+"]
    assert any("import json" in l for l in added)
    assert not files[0].is_new_file


def test_new_util_file_detected():
    """Test that new util files are flagged."""
    validator = PonytailValidator()

    diff = """diff --git a/some/util_helper.py b/some/util_helper.py
new file mode 100644
--- /dev/null
+++ b/some/util_helper.py
@@ -0,0 +1,3 @@
+def helper():
+    pass
"""
    violations = validator.validate(diff)
    util_violations = [v for v in violations if v.rule_name == "no_new_utils_file"]
    assert len(util_violations) > 0, "Should flag new util file"


def test_new_import_stdlib_replacement():
    """Test that known stdlib replacements are suggested (requests -> urllib.request)."""
    validator = PonytailValidator()

    diff = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,2 +1,3 @@
 import os
+import requests
"""
    violations = validator.validate(diff)
    stdlib_violations = [v for v in violations if v.rule_name == "stdlib_over_pypi"]
    assert len(stdlib_violations) > 0, "Should suggest urllib.request over requests"


def test_new_import_no_stdlib_replacement():
    """Test that imports without stdlib replacement need JUSTIFICATION."""
    validator = PonytailValidator()

    # Use a lib NOT in REPLACEMENT_MAP to trigger no_new_deps_without_justification
    diff = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,2 +1,3 @@
 import os
+import flask
+JUSTIFICATION: needed for HTTP routing
"""
    violations = validator.validate(diff)
    # With JUSTIFICATION present, should NOT flag even for non-stdlib libs
    just_violations = [v for v in violations
                       if v.rule_name == "no_new_deps_without_justification"]
    assert len(just_violations) == 0, "JUSTIFICATION should suppress the violation"


def test_auto_fixer():
    """Test the auto-fixer."""
    fixer = AutoFixer()

    code = "import requests\nresponse = requests.get('http://example.com')\n"
    fixed = fixer.fix_stdlib_replacement(code, "requests", "urllib.request")
    assert "import urllib.request" in fixed


def test_format_report_empty():
    """Test report with no violations."""
    validator = PonytailValidator()
    report = validator.format_report([])
    assert "No violations" in report


if __name__ == "__main__":
    test_diff_parser()
    test_new_util_file_detected()
    test_new_import_stdlib_replacement()
    test_new_import_no_stdlib_replacement()
    test_auto_fixer()
    test_format_report_empty()
    print("All Ponytail tests passed!")
