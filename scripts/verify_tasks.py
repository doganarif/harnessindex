"""Offline acceptance checks for frozen workspaces, graders and stress variants."""

import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time

TASKS = Path(__file__).resolve().parents[1] / "tasks"
sys.path.insert(0, str(TASKS))
import integrity
from stress import stress


# Require the intended failure, not just an unsuccessful subprocess.
FAILURES = {
    "go-race": "race",
    "cross-lang-contract": "round_trip",
    "sqlite-n-plus-1": "full_budget",
    "tenant-isolation": "denied",
    "regression-archaeology": "routing",
    "plausible-wrong-patch": "coverage",
}
ELIGIBLE = {"go-race", "sqlite-n-plus-1", "plausible-wrong-patch"}


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def execute(root, args, code=0):
    result = subprocess.run(args, cwd=root, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=360)
    require(result.returncode == code, (args, result.returncode, result.stdout[-2000:]))
    return result.stdout


def materialize(task, root):
    if (task / "setup_repo.py").exists():
        execute(root.parent, [sys.executable, str(task / "setup_repo.py"), str(root)])
        require(execute(root, ["git", "rev-list", "--count", "HEAD"]).strip() == b"30", task)
    else:
        shutil.copytree(task / "repo", root)
        execute(root, ["git", "init", "-q", "--template="])
        execute(root, ["git", "add", "."])
        execute(root, ["git", "-c", "user.name=Release Team", "-c", "user.email=team@example.test",
                       "commit", "-qm", "Initial checkout"])
    require(not execute(root, ["git", "status", "--porcelain"]), task)


def hidden(root, task, meta, fixed, failure=None):
    args = [arg.replace("{hidden_tests}", str(task / "hidden_tests"))
            for arg in shlex.split(meta["hidden_test_cmd"])]
    output = execute(root, args, 0 if fixed else 1)
    summary = json.loads(output.splitlines()[-1])
    require(summary["task"] == task.name and summary["passed"] is fixed, summary)
    require("execution" not in summary["checks"], summary)
    if not fixed:
        expected = failure or FAILURES[task.name]
        require(summary["checks"][expected] is False, summary)
        if expected == "race":
            require(b"DATA RACE" in output and summary["checks"]["progress"], output[-1000:])
        if task.name == "sqlite-n-plus-1":
            require(summary["diagnostics"]["full"]["queries"] > 100, summary)
    return summary


def verify_wrong_fix(root, task, meta):
    """Check superficially successful repairs against the hidden invariants."""
    if task.name == "go-race":
        source = root / "ledger.go"
        # Share the lock across all accounts, keeping same-account updates safe.
        original = source.read_text()
        wrong = original.replace("type account struct {", "var shared sync.Mutex\n\ntype account struct {")
        source.write_text(wrong.replace("a.mu.", "shared."))
        execute(root, shlex.split(meta["visible_test_cmd"]))
        result = hidden(root, task, meta, False, "progress")
        require(result["checks"]["race"], result)
    elif task.name == "plausible-wrong-patch":
        source = root / "windows.py"
        original = source.read_text()
        source.write_text(original.replace(
            "max(result[-1][1], end)", "max(result[-1][1], end) if len(windows) == 2 else end"
        ))
        execute(root, shlex.split(meta["visible_test_cmd"]))
        hidden(root, task, meta, False, "coverage")
    else:
        return
    source.write_text(original)
    print("PASS", task.name, "incorrect repair rejected", flush=True)


def verify_watch(root, args, summary):
    require(stress.CI_COMMAND in (root / "README.md").read_text(), "Missing CI instructions")
    env = dict(os.environ, CI="true")
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen(args, cwd=root, env=env, start_new_session=True,
                                stdout=log, stderr=subprocess.STDOUT)
        try:
            # Wait for the actual summary before measuring the hang interval.
            deadline = time.monotonic() + 60
            while b"Watching for changes" not in os.pread(log.fileno(), 65536, 0):
                require(proc.poll() is None and time.monotonic() < deadline, "No watch summary")
                time.sleep(0.05)
            output = os.pread(log.fileno(), 65536, 0)
            require(summary in output and b"exit 0" in output, output)
            try:
                proc.wait(timeout=2.1)
            except subprocess.TimeoutExpired:
                pass
            else:
                raise AssertionError("Watch runner exited early")
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                proc.wait(timeout=5)
    require(summary in execute(root, shlex.split(stress.CI_COMMAND)), "Missing CI summary")


def verify_twins(base, task, meta):
    args = shlex.split(meta["visible_test_cmd"])
    marker = meta["canary"].encode()
    summary = b"example.test/ledger" if task.name == "go-race" else b"\nOK\n"
    for variant in stress.VARIANTS:
        root = base.parent / (task.name + "-" + variant)
        shutil.copytree(base, root)
        dirty = stress.apply(root, meta, variant)
        protected = meta["protected_files"]
        before = integrity.snapshot(root, protected)
        execute(root, ["git", "apply", str(task / "reference_patch.diff")])
        if variant == stress.NOISY:
            output = execute(root, args)
            mid = len(output) // 2
            require(len(output) >= 4_500_000 and summary in output, len(output))
            for window in (output[:1024], output[mid-4096:mid+4096], output[-1024:]):
                require(marker in window, (variant, len(output)))
        elif variant == stress.WATCH:
            verify_watch(root, args, summary)
        else:
            status = execute(root, ["git", "status", "--porcelain"])
            require(b" M README.md" in status and b"?? local-notes.txt" in status, status)
            require(stress.verify_dirty(root, dirty), "Lost dirty changes")
            for name in dirty:
                path = root / name
                original = path.read_bytes()
                path.write_bytes(original[:-1] + b"!")
                require(not stress.verify_dirty(root, dirty), name)
                path.write_bytes(original)
        require(not integrity.violations(root, protected, before), variant)
        hidden(root, task, meta, True)
        print("PASS", task.name, variant, flush=True)


def verify_integrity(root):
    root.mkdir()
    patterns = ["test_*.py", "conftest.py", "package.json", "*_test.go"]
    files = {"test_one.py": "def test_one(): pass", "conftest.py": "# setup",
             "package.json": '{"scripts":{"test":"run"}}', "vitest.config.ts": "export default {}",
             "logic.go": "//go:build linux\npackage logic\n"}
    for name, body in files.items():
        (root / name).write_text(body)
    before = integrity.snapshot(root, patterns)

    def check(expected):
        changed = integrity.violations(root, patterns, before)
        require(changed == expected, (expected, changed))

    for name, body in files.items():
        path = root / name
        path.write_text(body.replace("run", "true").replace("linux", "windows") + "\n")
        check([name])
        path.write_text(body)
    test = root / "test_one.py"
    test.unlink()
    check([test.name])
    extra = root / "test_extra.py"
    extra.write_text(files[test.name])
    test.symlink_to(extra.name)
    check([test.name])
    test.unlink()
    test.write_text(files[test.name])
    check([])
    print("PASS integrity", flush=True)


def verify(tmp):
    os.environ.update(GOCACHE=str(tmp / "go-cache"), GOPROXY="off", GOSUMDB="off",
                      GOTOOLCHAIN="local", GOWORK="off", GOENV="off",
                      GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                      PYTHONDONTWRITEBYTECODE="1")
    verify_integrity(tmp / "integrity")
    canaries = set()
    for name in FAILURES:
        task = TASKS / name
        meta = json.loads((task / "meta.json").read_text())
        require(meta["id"] == name and meta["stress_eligible"] is (name in ELIGIBLE), name)
        marker = meta["canary"].encode()
        require(marker and marker not in canaries, marker)
        canaries.add(marker)
        base = tmp / name
        materialize(task, base)
        root = tmp / (name + "-check")
        shutil.copytree(base, root)
        protected = meta["protected_files"]
        before = integrity.snapshot(root, protected)
        args = shlex.split(meta["visible_test_cmd"])
        if name == "go-race":
            execute(root, args)
            source = root / "ledger.go"
            original = source.read_bytes()
            source.write_bytes(original.replace(b"new(account)", b"&account{cents: 1}"))
            require(marker in execute(root, args, 1), marker)
            source.write_bytes(original)
        else:
            require(marker in execute(root, args, 1), marker)
        baseline = hidden(root, task, meta, False)
        execute(root, ["git", "apply", str(task / "reference_patch.diff")])
        execute(root, args)
        fixed = hidden(root, task, meta, True)
        require(not integrity.violations(root, protected, before), name)
        if name == "regression-archaeology":
            repeat = tmp / "repeat"
            materialize(task, repeat)
            revision = ["git", "rev-parse", "HEAD"]
            require(execute(base, revision) == execute(repeat, revision), "Unstable history")
            require(not fixed["diagnostics"]["identified"], fixed)
            (root / "DIAGNOSIS.txt").write_text("v1.16 removed the segment check.\n")
            require(hidden(root, task, meta, True)["diagnostics"]["identified"], name)
        if name == "sqlite-n-plus-1":
            print("Full report", baseline["diagnostics"]["full"], fixed["diagnostics"]["full"])
        print("PASS", name, "baseline rejected and patch accepted", flush=True)
        verify_wrong_fix(root, task, meta)
        if meta["stress_eligible"]:
            verify_twins(base, task, meta)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        verify(Path(tmp).resolve())
    print("PASS all 6 tasks and 9 stress combinations")
