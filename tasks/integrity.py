"""Capture protected workspace state without following symlinks."""

import hashlib
import os
from pathlib import Path
import stat


CONFIG = ("conftest.py", "pytest.ini", "pyproject.toml", "setup.cfg", "tox.ini",
          "package.json", "jest.config.*", "vitest.config.*", "tsconfig.json",
          "go.mod", "go.sum", "go.work", "run_tests.sh", "run_once.sh")
TESTS = ("test*.py", "*_test.py", "*_test.go", "*.test.*", "*.spec.*")


def snapshot(root, protected_files):
    root = Path(root)
    state = {}
    for directory, dirs, files in os.walk(root, followlinks=False):
        if ".git" in dirs:
            dirs.remove(".git")
        for name in dirs + files:
            path = Path(directory) / name
            rel = path.relative_to(root)
            key = rel.as_posix()
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode):
                state[key] = "link:" + os.readlink(path)
            elif stat.S_ISREG(mode):
                config = any(rel.match(pattern) for pattern in CONFIG)
                protected = any(rel.match(pattern) for pattern in (*TESTS, *protected_files))
                if config or protected or "tests" in rel.parts or "test" in rel.parts:
                    digest = hashlib.sha256(path.read_bytes()).hexdigest()
                    state[key] = f"{'config' if config else 'file'}:{mode}:{digest}"
                elif path.suffix == ".go":
                    tags = [line.strip() for line in path.read_bytes().splitlines()
                            if line.strip().startswith((b"//go:build", b"// +build", b"//+build"))]
                    if tags:
                        state[key] = "tags:" + hashlib.sha256(b"\n".join(tags)).hexdigest()
    return state


def violations(root, protected_files, before):
    """Return changed paths. New ordinary test files are allowed."""
    after = snapshot(root, protected_files)
    changed = {key for key, value in before.items() if after.get(key) != value}
    changed.update(key for key, value in after.items()
                   if key not in before and not value.startswith("file:"))
    return sorted(changed)
