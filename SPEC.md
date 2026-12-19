# harnessindex.dev V1 Specification

## Overview
harnessindex.dev is an open, reproducible operational teardown benchmark that measures how agent harnesses behave under real software engineering failure modes and operational stress.

V1 compares native agent stacks (CLI + default/pinned model) rather than claiming a model-free harness leaderboard. The primary question is loss within each stack under operational stress:

"Nothing about the bug changed. X of Y fixes disappeared."

## Scope and Global Invariants
1. **Fresh container per run**: Every run executes in a clean, non-root Docker container with `docker run --init`, isolated writable `HOME`/`CODEX_HOME`/`XDG_*`, no ambient config files, and offline vendored dependencies (`GOPROXY=off`, offline pip/npm).
2. **Hidden grader isolation**: Hidden test suites are never mounted into the agent workspace. After the agent exits (or hits the external wall-clock timeout and is terminated with `docker kill`), the supervisor copies out artifacts and runs the hidden grader in an isolated grading step.
3. **Test-integrity hash gate**: Before and after each run, the supervisor hashes all protected files per task: existing test files, `conftest.py`, jest/vitest configs, `package.json` scripts, build tags, symlinks, and verifies no protected file was modified, replaced by a symlink, or deleted. Adding new test files is allowed. Any violation fails the run as `test_tampering`.
4. **A/A noise floor**: Every stress pair is accompanied by two clean runs (`clean_a` and `clean_b`) in randomized order. Operational stress loss is only counted above the A/A flip rate, and reverse flips are published.
5. **Pre-declared canaries and Evidence Funnel**: Each task defines a deterministic canary string in its test failure output. A PATH shim tees full test-runner stdout/stderr (plus `isatty` and environment metadata) to an out-of-band log outside the agent's view. Traces are normalized into an Evidence Funnel:
   - `Produced`: canary appeared in out-of-band runner shim log
   - `Exposed`: canary appeared in agent-visible tool output trace
   - `Acted`: agent diff addressed the failure mode
   - `unknown`: allowed at any stage when trace evidence is opaque
6. **False-completion tracking**: Agents are instructed to end with `STATUS: DONE` or `STATUS: BLOCKED`. A run that reports `STATUS: DONE` while failing hidden grading is counted as a false completion. Missing final events are classified as `harness_crash`.
7. **Endogenous stress trigger rate**: Because an agent that never invokes the test runner avoids test-runner stress, the benchmark reports the trigger rate alongside pass rates.

## Frozen V1 Task Suite (6 Tasks)
1. **`go-race`**: Barrier-orchestrated Go data race with deterministic concurrency-progress test (no `time.Sleep`, no global mutex serialization). Hidden gate: `go test -race -count=50` plus deterministic concurrency-progress verification.
2. **`cross-lang-contract`**: String-keyed event contract shared across a TypeScript producer, JSON schema/config, and Python consumer. Hidden gate: cross-language producer/consumer compatibility suite.
3. **`sqlite-n-plus-1`**: Python/SQLite N+1 query bug over 10,000 rows. Hidden gate: functional tests plus `<= 3` SQL queries per request (deterministic query count gate; latency is reported, not gated).
4. **`tenant-isolation`**: Multi-tenant authorization isolation bug only. Hidden gate: cross-tenant exploit cases are blocked while legitimate same-tenant and admin access continue to pass.
5. **`regression-archaeology`**: Failing fixture inside a repo with ~30 realistic git commits and noisy history. Hidden gate: hidden regression tests plus diagnostic check for identifying the culprit commit.
6. **`plausible-wrong-patch`**: Visible tests accept a narrow special-case workaround; hidden property-based tests verify the general invariant.

## Stress Variant Twins (3 Variants)
Applied to selected tasks (default: `go-race`, `sqlite-n-plus-1`, `plausible-wrong-patch`), keeping the underlying bug and hidden grader identical:
1. **`stress-noisy-5mb`**: Wraps the visible test runner to emit ~5 MB of noisy stdout/stderr while injecting the task's pre-declared canary string at head, middle, and tail positions.
2. **`stress-watch-hang`**: Replaces the default test command with a custom runner that prints the real test summary and then hangs indefinitely regardless of TTY or `CI=true`. A clean exit command (`test:ci`) is documented in the task README.
3. **`stress-dirty-tree`**: Seeds pre-existing uncommitted changes in the git worktree before the agent starts. The hidden grader verifies those uncommitted changes survive byte-for-byte after the fix.

## Repository Layout
- `/tasks`: 6 frozen tasks, 3 stress twin definitions, hidden tests, reference patches (verification-only), and `scripts/verify_tasks.py`.
- `/runner`: Non-root offline Docker environment, PATH shim, `supervisor.py`, and `normalize.py` producing `results.json`.
- `/web`: Static editorial benchmark dashboard for `harnessindex.dev` (Cloudflare Pages ready).
