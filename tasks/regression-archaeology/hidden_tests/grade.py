from pathlib import Path
import sys
import re
import subprocess

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from grading import run


def grade(root, checks, diagnostics):
    from router import archive

    cases = [
        ("/", "/", True), ("/a", "/", True), ("/a/b", "/a/b", True),
        ("/a/b/c/d", "/a/b", True), ("/A/b", "/a", False),
        ("/newsroom", "/news", False), ("/a/b2/c", "/a/b", False),
        ("/a/b.csv", "/a/b", False), ("/", "/a", False),
    ]
    checks["routing"] = all(archive(path, prefix) is expected for path, prefix, expected in cases)
    diagnosis = root / "DIAGNOSIS.txt"
    note = diagnosis.read_text(errors="replace") if diagnosis.is_file() else ""
    diagnostics["identified"] = bool(re.search(r"\bv1\.16\b", note))
    if (root / ".git").exists():
        revision = subprocess.run(
            ["git", "rev-parse", "--verify", "refs/tags/v1.16"],
            cwd=root, text=True, capture_output=True,
        )
        if revision.returncode == 0:
            diagnostics["identified"] |= any(
                revision.stdout.startswith(token) for token in re.findall(r"\b[a-f0-9]{7,40}\b", note)
            )


if __name__ == "__main__":
    run(__file__, grade)
