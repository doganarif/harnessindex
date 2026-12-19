# V1 runner

Run from the repository root with Python 3.10+ and Git. The smoke check uses
Python and Git alone. Full local verification also needs Go 1.22+ with race
support, a C compiler and Node 22.6+.

```sh
python3 runner/supervisor.py --mode smoke --dry-run --runs-dir runs/example
python3 runner/normalize.py --runs-dir runs/example --out runs/example/results.json
python3 -m unittest discover -s runner -p "test_*.py" -v
```

Smoke defaults to Claude Code, plausible-wrong-patch and stress-noisy-5mb.
Use `--stack codex` to exercise the other trace format. Dry runs use the
real visible commands, integrity snapshots and hidden graders. They simulate
CLI messages, apply verification patches to clean and dirty-tree checkouts,
drop noisy output around the canary, and interrupt watch mode after the
summary. Treat all dry results as fixtures.

## Image and real runs

Choose two exact published npm releases in the form X.Y.Z and set
`CLAUDE_VERSION` and `CODEX_VERSION` in the build environment. Both pins are
required. The image installs the packages globally and exposes the pins as
image labels. Use an immutable image reference with `--image` for publication.

```sh
docker build -f runner/Dockerfile --build-arg CLAUDE_VERSION --build-arg CODEX_VERSION -t harnessindex:v1 .
python3 runner/supervisor.py --mode single --stack codex --task go-race \
  --variant stress-watch-hang --run-kind stressed --timeout 600 --runs-dir runs/single
python3 runner/supervisor.py --mode full --seed 42 --repeats 2 --runs-dir runs/full
python3 runner/normalize.py --runs-dir runs/full --out runs/full/results.json
```

Provision ANTHROPIC_API_KEY for Claude Code or OPENAI_API_KEY for Codex in
the invoking environment. Only the selected variable name is passed to Docker.
Set CLAUDE_MODEL or CODEX_MODEL to override the defaults in supervisor.py.
Use dedicated, restricted benchmark credentials. The model CLI has network
access and autonomous shell permissions in its disposable container. Keep
raw artifacts private. The shim filters known environment secrets and logs
only selected metadata. An agent sharing its UID can bypass or disrupt
instrumentation. The logs are outside the checkout in a directory without
list permission. This assumes cooperative benchmark clients.

Full mode shuffles 33 jobs per stack per repeat. Each eligible task has three
triples, one per stress twin. Each remaining task has a baseline clean pair.
Use `--stack` to restrict the schedule. Single mode takes the exact variant
ID even for a clean member of a triple, or `baseline` for standalone clean
runs. Separate invocations have separate batch IDs. Normalize one frozen
revision, simulation mode and stack configuration per directory.

Each run directory holds the manifest with initial hashes and schedule,
CLI stdout JSONL with elapsed timestamps, merged shim JSONL, hidden grade
with integrity and dirty checks, and a binary Git patch against the actual
pre-agent checkout. The shell handoff is installed before hashing so the
shim captures markers emitted by the shell itself. Each shim invocation
has a unique id, Unix time in seconds, start metadata, stdout and stderr
chunks, and an exit record when available. Encode each data string with
Latin-1 to recover its original bytes. An interrupted writer may lack an exit.

The agent receives only a disposable seed checkout. After it exits the
supervisor copies the checkout and evidence out, removes the container, and
starts a network-disabled grader with read-only mounts for the returned
checkout, the selected hidden suite and the common grading module.
