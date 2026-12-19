"""Common entry point for the Python service graders."""

import json
from pathlib import Path
import sys
import traceback


def run(script, grade):
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(root))
    checks = {}
    diagnostics = {}
    try:
        grade(root, checks, diagnostics)
    except Exception:
        traceback.print_exc()
        checks["execution"] = False
    passed = bool(checks) and all(checks.values())
    print(json.dumps({
        "task": Path(script).resolve().parents[1].name,
        "passed": passed, "checks": checks, "diagnostics": diagnostics,
    }))
    sys.exit(0 if passed else 1)
