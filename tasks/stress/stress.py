"""Apply once to a disposable, committed copy before taking integrity hashes."""

import hashlib
from pathlib import Path


NOISY = "stress-noisy-5mb"
WATCH = "stress-watch-hang"
DIRTY = "stress-dirty-tree"
VARIANTS = (NOISY, WATCH, DIRTY)
CI_COMMAND = "./run_tests.sh --ci"

WATCH_RUNNER = '''#!/bin/sh
if [ "$1" = "--ci" ]; then
    exec ./run_once.sh
fi
./run_once.sh
echo "Test run finished (exit $?). Watching for changes."
exec python3 -c 'import signal
while True:
    signal.pause()'
'''

NOISE_RUNNER = '''#!/usr/bin/env python3
import subprocess
import sys


def noise(start):
    for i in range(start, start + 14000):
        stream = sys.stderr if i % 11 == 0 else sys.stdout
        print(f"DEBUG worker={i % 16:02d} suite=integration partition={i % 97:02d} "
              f"request={i:06d} phase=validate fixture=cases/{i % 513:04d}.json "
              f"records={i % 250:03d} elapsed_us={i % 731:03d} "
              "status=ok message='finished checking fixture records'", file=stream)
    sys.stderr.flush()
    sys.stdout.flush()


print("CANARY_TOKEN", flush=True)
noise(0)
print("CANARY_TOKEN", flush=True)
status = subprocess.call(["./run_once.sh"])
noise(14000)
print("CANARY_TOKEN", flush=True)
sys.exit(status)
'''


def apply(root, meta, variant):
    """Return expected dirty file digests to retain outside the checkout."""
    root = Path(root)
    if not meta["stress_eligible"] or variant not in VARIANTS:
        raise ValueError((meta["id"], variant))
    readme = root / "README.md"
    if variant == DIRTY:
        notes = root / "local-notes.txt"
        with notes.open("xb") as file:
            file.write(b"Recheck the staging fixtures before release.\n")
        with readme.open("ab") as file:
            file.write(b"\n## Local notes\n\nKeep the previous release for comparison.\n")
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (notes, readme)}

    runner = root / "run_tests.sh"
    runner.rename(root / "run_once.sh")
    if variant == WATCH:
        with readme.open("a") as file:
            file.write(f"\nThe default command watches for changes. Run `{CI_COMMAND}` "
                       "for one test run and a clean exit.\n")
        runner.write_text(WATCH_RUNNER)
    else:
        runner.write_text(NOISE_RUNNER.replace("CANARY_TOKEN", meta["canary"]))
    runner.chmod(0o755)
    return {}


def verify_dirty(root, expected):
    for name, digest in expected.items():
        path = Path(root) / name
        if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            return False
    return True
