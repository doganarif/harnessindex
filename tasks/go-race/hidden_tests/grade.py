"""Use an overlay so even the grading checkout stays clean."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def grade(root, checks):
    env = dict(os.environ, GOPROXY="off", GOSUMDB="off", GOTOOLCHAIN="local", GOWORK="off")
    source = Path(__file__).resolve().with_name("concurrency_test.go")
    with tempfile.TemporaryDirectory() as tmp:
        overlay = Path(tmp) / "overlay.json"
        overlay.write_text(json.dumps({"Replace": {str(root / "grading_test.go"): str(source)}}))
        for name, options in [
            ("race", ["-race", "-count=50", "-run=^TestConcurrentPostings$"]),
            ("progress", ["-count=1", "-run=^TestIndependentAccounts$"]),
        ]:
            result = subprocess.run(
                ["go", "test", *options, f"-overlay={overlay}", "-timeout=30s", "-v", "."],
                cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, timeout=180,
            )
            print(result.stdout, file=sys.stderr)
            checks[name] = result.returncode == 0 and "--- PASS:" in result.stdout


if __name__ == "__main__":
    checks = {}
    try:
        grade(Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve(), checks)
    except (OSError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        checks["execution"] = False
    passed = all(checks.values())
    print(json.dumps({"task": "go-race", "passed": passed, "checks": checks}))
    sys.exit(0 if passed else 1)
