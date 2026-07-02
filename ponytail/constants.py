"""Ponytail constants — shared between rules_engine and fixer.

Breaking circular import: rules_engine → fixer → rules_engine.
"""

REPLACEMENT_MAP = {
    "requests": "urllib.request",
    "simplejson": "json",
    "pytz": "datetime.timezone",
    "python-dotenv": "os.environ",
    "toml": "tomllib",
}

_STDLIB_MODULES = {
    "os", "sys", "re", "json", "csv", "math", "random", "datetime",
    "collections", "itertools", "functools", "pathlib", "typing",
    "subprocess", "shutil", "tempfile", "hashlib", "base64",
    "urllib", "http", "socket", "smtplib", "email",
    "html", "textwrap", "string", "io", "struct", "abc",
    "argparse", "configparser", "logging", "warnings", "traceback",
    "unittest", "doctest", "timeit",
    "multiprocessing", "threading", "concurrent",
    "sqlite3", "zoneinfo", "dataclasses", "enum",
    "inspect", "ast", "compileall",
    "pickle", "shelve", "marshal", "dbm",
    "tarfile", "zipfile", "gzip", "bz2", "lzma",
    "glob", "fnmatch", "linecache", "fileinput",
    "stat", "filecmp", "difflib", "pprint",
    "numbers", "decimal", "fractions", "statistics",
    "calendar", "locale", "gettext",
    "copy", "pprint", "types", "weakref",
    "contextlib", "signal", "atexit",
    "ssl", "ensurepip",
    "__future__", "builtins",
}
