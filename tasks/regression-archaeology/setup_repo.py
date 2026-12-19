"""Build the archive router history in an empty directory."""

import json
import os
from pathlib import Path
import subprocess
import sys


README = """# Archive router

Run `./run_tests.sh`. A recent change sent an unrelated path to cold storage.
Restore the original behavior of `router.archive(path, prefix)` for absolute
paths with no trailing slash except root. Match the exact prefix or its
descendants, case sensitively. The root prefix includes every path.

Inspect the history. Optionally record the introducing commit's short hash
or release tag and your reasoning in DIAGNOSIS.txt.
"""
TEST = """import json
from pathlib import Path
import unittest

from router import archive


class RoutingTest(unittest.TestCase):
    def test_examples(self):
        for file in sorted(Path("fixtures").glob("*.json")):
            path, prefix, expected = json.loads(file.read_text())
            with self.subTest(path=path):
                self.assertEqual(archive(path, prefix), expected,
                                 "CANARY_REGRESSION_ARCHAEOLOGY_A32F")
"""
RUN = """#!/bin/sh
python3 -B -m unittest discover -v || {
    status=$?
    echo 'CANARY_REGRESSION_ARCHAEOLOGY_A32F' >&2
    exit "$status"
}
"""
ROUTER = '''def archive(path, prefix):
    return prefix == "/" or path == prefix or path.startswith(prefix + "/")
'''


def setup_repo(target):
    root = Path(target).resolve()
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        raise ValueError("Expected an empty checkout")
    env = dict(PATH=os.environ["PATH"], HOME=str(root), GIT_CONFIG_NOSYSTEM="1",
               GIT_AUTHOR_NAME="Release Team", GIT_COMMITTER_NAME="Release Team",
               GIT_AUTHOR_EMAIL="team@example.test", GIT_COMMITTER_EMAIL="team@example.test")

    def git(*args):
        subprocess.run(["git", *args], env=env, cwd=root, check=True)

    git("init", "-q", "--template=", "-b", "main", "--object-format=sha1")
    number = 0

    def commit(subject, **files):
        nonlocal number
        number += 1
        for name, body in files.items():
            dest = root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(body, encoding="utf-8")
            dest.chmod(0o755 if name.endswith(".sh") else 0o644)
        stamp = f"2025-03-{number:02d}T12:00:00+0000"
        env.update(GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
        git("add", ".")
        git("commit", "-qm", subject)
        git("tag", f"v1.{number}")

    def fixture(name, path, prefix, expected):
        row = json.dumps([path, prefix, expected]) + "\n"
        commit("Cover " + name.replace("_", " "), **{f"fixtures/{name}.json": row})

    commit("Start archive router", **{"router.py": ROUTER, "README.md": "# Archive router\n"})
    commit("Discover routing fixtures", **{"test_router.py": TEST, "run_tests.sh": RUN})
    fixture("exact_match", "/logs", "/logs", True)
    fixture("nested_logs", "/logs/old", "/logs", True)
    fixture("active_data", "/active", "/logs", False)
    commit("Keep bytecode out of releases", **{".gitignore": "__pycache__/\n"})
    commit("Document local checks", **{"README.md": "# Archive router\n\nRun `./run_tests.sh`.\n"})
    fixture("root_policy", "/tmp", "/", True)
    fixture("case_sensitive_paths", "/Logs", "/logs", False)
    catalog = {}
    routes = ["exports", "reports", "backups", "metrics", "audit", "images", "snapshots", "receipts"]
    for index, name in enumerate(routes):
        catalog[name] = f"/{name}/old"
        commit(f"Register {name} retention path",
               **{"policies.json": json.dumps(catalog, indent=2) + "\n"})
        fixture(name + "_policy", f"/{name}/old/2024", catalog[name], True)
        if index == 2:
            commit("Short circuit common path comparisons", **{
                "router.py": ROUTER.replace('path == prefix or path.startswith(prefix + "/")',
                                           'path.startswith(prefix)')
            })
        if index == 4:
            commit("List configured retention paths", **{"list_paths.py":
                   'import json\nfrom pathlib import Path\n\n'
                   'for path in json.loads(Path("policies.json").read_text()).values():\n'
                   '    print(path)\n'})
        if index == 6:
            commit("Explain policy file format", **{"POLICIES.md":
                   "Each key names a collection. Its value is an absolute archive prefix.\n"})
    commit("Document path matching rules", **{"README.md": README})
    fixture("sibling_collection", "/logs-live/2025", "/logs", False)


if __name__ == "__main__":
    setup_repo(sys.argv[1])
