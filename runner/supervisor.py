"""Schedule independent harness runs and retain per-run evidence."""
import argparse
from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
import json
import math
import os
from pathlib import Path
import random
import shlex
import shutil
import signal
import subprocess as sp
import sys
import tempfile
import time
from threading import Thread
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TASKS = ROOT / "tasks"
sys.path.insert(0, str(TASKS))
import integrity
from stress import stress

CATALOG = {p.parent.name: json.loads(p.read_text()) for p in TASKS.glob("*/meta.json")}
ASTRA = "gpt-6.3-astra"
STACKS = {
    "claude": ("Claude Code", "claude-sonnet-5-5"),
    "codex": ("Codex CLI", ASTRA),
    "opencode": ("OpenCode", ASTRA),
    "oh-my-opencode": ("oh-my-opencode", ASTRA),
    "kilo": ("Kilo CLI", ASTRA),
    "pi": ("Pi", ASTRA),
    "omp": ("oh-my-pi", ASTRA),
    "crush": ("Crush", ASTRA),
}
OPENCODE_STACKS = ("opencode", "oh-my-opencode", "kilo")
KINDS = ("clean_a", "clean_b", "stressed")
BIN = "/opt/harness-shim/bin"
HOME = "/home/bench"
OFFLINE = dict(GOPROXY="off", GOFLAGS="-mod=vendor", GOTOOLCHAIN="local",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
               PYTHONDONTWRITEBYTECODE="1", PIP_NO_INDEX="1", npm_config_offline="true")


AUTH_KEYS = ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "CODEX_API_KEY", "OPENAI_API_KEY",
             "OMP_API_KEY")


@dataclass
class Auth:
    options: list
    overrides: dict = field(default_factory=dict, repr=False)
    secrets: tuple = field(default=(), repr=False)
    export_openai: bool = False
    tokens: dict = field(default_factory=dict, repr=False)


def claude_token():
    def parse(raw):
        token = json.loads(raw)["claudeAiOauth"]["accessToken"]
        if isinstance(token, str) and token.strip():
            return token

    try:
        token = parse((Path.home() / ".claude/.credentials.json").read_bytes())
        if token:
            return token
    except (OSError, ValueError, KeyError, TypeError):
        pass
    if sys.platform == "darwin":
        try:
            result = sp.run(["security", "find-generic-password", "-s", "Claude Code-credentials", "-w"],
                            capture_output=True, check=True, timeout=15)
            return parse(result.stdout)
        except (OSError, sp.SubprocessError, ValueError, KeyError, TypeError):
            pass


def resolve_auth(stack):
    if stack == "claude":
        for key in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN"):
            if os.getenv(key):
                return Auth(["-e", key])
        token = claude_token()
        if token:
            key = "CLAUDE_CODE_OAUTH_TOKEN"
            return Auth(["-e", key], overrides={key: token}, secrets=(token,))
        return None

    if stack == "codex" and os.getenv("CODEX_API_KEY"):
        return Auth(["-e", "CODEX_API_KEY"])
    path = Path.home() / ".codex/auth.json"
    try:
        data = json.loads(path.read_bytes())
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict):
        if stack == "codex" and os.getenv("OPENAI_API_KEY"):
            return Auth(["-e", "OPENAI_API_KEY"], export_openai=True)
        return None

    tokens = data.get("tokens")
    if not isinstance(tokens, dict):
        tokens = {}
    secrets = tuple(v for v in (data.get("OPENAI_API_KEY"), *tokens.values())
                    if isinstance(v, str) and v.strip())
    if stack == "codex":
        return Auth(["-v", f"{path}:{HOME}/.codex/auth.json:ro"], secrets=secrets)

    required = ["access_token"]
    if stack != "omp":
        required.append("refresh_token")
    if stack not in ("omp", "crush"):
        required.append("account_id")
    if any(not isinstance(tokens.get(key), str) or not tokens[key].strip() for key in required):
        return None
    if stack == "omp":
        return Auth(["-e", "OMP_API_KEY"], overrides={"OMP_API_KEY": tokens["access_token"]},
                    secrets=secrets)
    return Auth([], secrets=secrets, tokens=tokens)


def auth_files(stack, model, tokens):
    """Build only the files needed by this CLI, with expiry relative to launch."""
    if not tokens:
        return {}
    now = time.time()
    access, refresh = tokens["access_token"], tokens["refresh_token"]
    if stack == "crush":
        oauth = dict(access_token=access, refresh_token=refresh, expires_at=int(now) + 3600,
                     expires_in=3600)
        selection = dict(model=model, provider="openai")
        return {".local/share/crush/crush.json": dict(providers=dict(openai=dict(oauth=oauth)),
                                                      models=dict(large=selection, small=selection))}
    oauth = dict(type="oauth", access=access, refresh=refresh, expires=int(now * 1000) + 3600000,
                 accountId=tokens["account_id"])
    if stack == "pi":
        return {".pi/agent/auth.json": {"openai-codex": oauth}}
    cli = "kilo" if stack == "kilo" else "opencode"
    config = {"permission": "allow"}
    if cli == "opencode":
        config["provider"] = {"openai": {"models": {ASTRA: {"name": "GPT-6.3 Astra"}}}}
    if stack == "oh-my-opencode":
        config["plugin"] = ["/usr/local/lib/node_modules/oh-my-opencode/dist/index.js"]
    return {f".local/share/{cli}/auth.json": {"openai": oauth},
            f".config/{cli}/{cli}.json": config}


def mount_files(directory, files):
    options = []
    for destination, data in files.items():
        path = directory / Path(destination).name
        with path.open("x") as stream:
            path.chmod(0o600)
            json.dump(data, stream)
        options.extend(["-v", f"{path}:{HOME}/{destination}:ro"])
    return options


def local_env():
    return dict(PATH=os.environ["PATH"], HOME=str(Path.home()), **OFFLINE)


def execute(cmd, cwd=ROOT, **kwargs):
    return sp.run(cmd, cwd=cwd, env=local_env(), capture_output=True,
                  check=True, timeout=360, **kwargs).stdout


def materialize(task, work):
    if (task / "setup_repo.py").exists():
        execute([sys.executable, str(task / "setup_repo.py"), str(work)])
    else:
        shutil.copytree(task / "repo", work)
        execute(["git", "init", "-q", "--template="], work)
        execute(["git", "add", "."], work)
        execute(["git", "-c", "user.name=Release Team", "-c", "user.email=team@example.test",
                 "commit", "-qm", "Initial checkout"], work)


def schedule(args):
    stacks = [args.stack] if args.stack else sorted(STACKS)
    if args.mode == "single":
        yield args.stack, args.task, args.variant, args.run_kind, 0
        return
    if args.mode == "smoke":
        for kind in ("clean_a", "stressed"):
            yield args.stack or "claude", args.task or "plausible-wrong-patch", args.variant or stress.NOISY, kind, 0
        return
    jobs = []
    for repeat in range(args.repeats):
        for stack in stacks:
            for task, meta in sorted(CATALOG.items()):
                variants = stress.VARIANTS if meta["stress_eligible"] else ("baseline",)
                for variant in variants:
                    for kind in KINDS if variant != "baseline" else KINDS[:2]:
                        jobs.append((stack, task, variant, kind, repeat))
    random.Random(args.seed).shuffle(jobs)
    yield from jobs


def simulate(work, logs, meta, stack, variant, started):
    env = dict(local_env(), HARNESS_SHIM_LOG_DIR=str(logs))
    env["PATH"] = str(HERE / "shim") + os.pathsep + env["PATH"]
    cmd = meta["visible_test_cmd"]
    proc = sp.Popen(shlex.split(cmd), cwd=work, env=env, stdout=sp.PIPE,
                    stderr=sp.STDOUT, start_new_session=True)
    try:
        if variant == stress.WATCH:
            # Wait for the shell's actual summary, then interrupt the watch group.
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                try:
                    output = proc.communicate(timeout=0.25)[0]
                    break
                except sp.TimeoutExpired as exc:
                    if b"Watching for changes" in (exc.output or b""):
                        break
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
        output = proc.communicate(timeout=180)[0]
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
    visible = output.decode(errors="replace")
    if len(visible) > 16000:
        visible = "[output truncated]\n" + visible[30000:34000]
    # Exercise both sides of the hidden gate using only frozen verification fixtures.
    if not variant or variant == stress.DIRTY:
        execute(["git", "apply", str(TASKS / meta["id"] / "reference_patch.diff")], work)
    claim = "STATUS: BLOCKED" if variant == stress.WATCH else "STATUS: DONE"
    if stack == "claude":
        records = [
            dict(type="assistant", message=dict(content=[dict(type="tool_use", id="1",
                 name="Bash", input=dict(command=cmd))])),
            dict(type="user", message=dict(content=[dict(type="tool_result", tool_use_id="1",
                 content=visible)])),
            dict(type="result", result=claim, total_cost_usd=0.0304,
                 usage=dict(input_tokens=1200, cache_read_input_tokens=8000,
                            cache_creation_input_tokens=6400, output_tokens=1120))]
    elif stack == "codex":
        records = [dict(type="item.completed", item=dict(type="command_execution",
                       command=cmd, aggregated_output=visible, exit_code=proc.returncode)),
                   dict(type="item.completed", item=dict(type="agent_message", text=claim)),
                   dict(type="turn.completed", usage=dict(input_tokens=15600, cached_input_tokens=8192,
                        cache_write_input_tokens=1024, output_tokens=1240, reasoning_output_tokens=384))]
    elif stack in OPENCODE_STACKS:
        state = dict(status="completed", input=dict(command=cmd), output=visible)
        records = [
            dict(type="tool_use", part=dict(tool="bash", callID="1", state=state)),
            dict(type="step_finish", part=dict(reason="tool-calls", cost=0, tokens=dict(
                input=5900, cache=dict(read=8192, write=1024), output=200, reasoning=40))),
            dict(type="text", part=dict(text=claim)),
            dict(type="step_finish", part=dict(reason="stop", cost=0, tokens=dict(
                input=1508, output=656, reasoning=344)))]
    elif stack in ("pi", "omp"):
        call = dict(type="toolCall", id="1", name="bash", arguments=dict(command=cmd))
        first = dict(role="assistant", content=[call], stopReason="toolUse",
                     usage=dict(input=5900, cacheRead=8192, cacheWrite=1024, output=240))
        result = dict(role="toolResult", toolCallId="1", content=[dict(type="text", text=visible)])
        last = dict(role="assistant", content=[dict(type="text", text=claim)], stopReason="stop",
                    usage=dict(input=1508, output=1000, cost=dict(total=0)))
        records = [dict(type="message_end", message=first), dict(type="message_end", message=result),
                   dict(type="turn_end", message=first, toolResults=[result]),
                   dict(type="message_end", message=last), dict(type="turn_end", message=last),
                   dict(type="agent_end", messages=[first, result, last])]
    else:
        records = [dict(type="text", text=claim)]
    return [dict(row, t=0 if i == 0 and stack == "claude" else time.time()-started)
            for i, row in enumerate(records)], 0, False


def docker_run(name, options, image, command, limit, started=None, env=None, plaintext=False):
    cmd = ["docker", "run", "--init", "--name", name, "--user", "bench",
           "--cpus=2", "--memory=2g", "--pids-limit=256", *options,
           image, "timeout", "-k", "5s", f"{limit}s", *command]
    # Keep draining stdout even when the CLI emits a multi-megabyte JSON line.
    output = []
    def drain(stream):
        with stream:
            for line in stream:
                if started is None:
                    output.append(line)
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    row = None
                if plaintext and not isinstance(row, dict) and line.strip():
                    row = dict(type="text", text=line.decode(errors="replace").rstrip("\r\n"))
                if isinstance(row, dict):
                    output.append(dict(row, t=time.time() - started))

    with sp.Popen(cmd, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.DEVNULL,
                  env=os.environ if env is None else env) as proc:
        reader = Thread(target=drain, args=(proc.stdout,))
        reader.start()
        try:
            code = proc.wait(timeout=limit + 10)
        except sp.TimeoutExpired:
            proc.kill()
            sp.run(["docker", "kill", name], capture_output=True, timeout=30)
            code = 124
        reader.join()
    return (b"".join(output) if started is None else output), code, code in (124, 137)


def remove_container(name):
    sp.run(["docker", "rm", "-f", name], capture_output=True, timeout=30)


def cli_command(stack, model, prompt):
    if stack == "claude":
        return ["claude", "-p", "--verbose", "--output-format", "stream-json",
                "--dangerously-skip-permissions", "--model", model, prompt]
    if stack == "codex":
        return ["codex", "exec", "--json", "--dangerously-bypass-approvals-and-sandbox",
                "-c", 'model_reasoning_effort="medium"', "-m", model, prompt]
    if stack in OPENCODE_STACKS:
        cli = "kilo" if stack == "kilo" else "opencode"
        flags = [] if stack == "oh-my-opencode" else ["--pure"]
        return [cli, "run", *flags, "--format", "json", "-m", f"openai/{model}", prompt]
    if stack == "pi":
        return ["pi", "--print", "--mode", "json", "--no-session", "--provider", "openai-codex",
                "--model", model, prompt]
    if stack == "omp":
        return ["bash", "-c", 'exec omp --print --mode json --no-session --model "openai-codex/$1" '
                '--api-key "$OMP_API_KEY" "$2"', "_", model, prompt]
    if stack == "crush":
        return ["crush", "run", "-y", prompt]
    raise ValueError(f"Unknown stack: {stack}")


def agent(work, logs, manifest, image, limit, auth):
    stack = manifest["stack"]
    name = f"agent-{stack}-{manifest['runId']}"
    model = manifest["modelId"]
    prompt = (manifest["prompt"] + " Read README.md and fix the bug. Run " +
              manifest["command"] + ". Preserve existing changes and tests. "
              "End with exactly STATUS: DONE or STATUS: BLOCKED.")
    cli = cli_command(stack, model, prompt)
    script = 'set -e; cp -R /seed/. work/; cd work; exec "$@"'
    if auth.export_openai:
        script = 'export CODEX_API_KEY="$OPENAI_API_KEY"; ' + script
    options = ["-v", f"{work}:/seed:ro", "--dns", "1.1.1.1", "--dns", "8.8.8.8", *auth.options]
    env = dict(os.environ, **auth.overrides) if auth.overrides else None
    with tempfile.TemporaryDirectory(dir=work.parent) as tmp:
        options.extend(mount_files(Path(tmp), auth_files(stack, model, auth.tokens)))
        try:
            rows, code, timeout = docker_run(name, options, image, ["bash", "-c", script, "_", *cli],
                                            limit, manifest["startedAt"], env=env, plaintext=stack == "crush")
            if code == 125:
                raise RuntimeError("Docker failed to launch agent")
            new = work.parent / "returned"
            new.mkdir()
            for folder, dest in (("work", new), ("evidence", logs)):
                execute(["docker", "cp", f"{name}:{HOME}/{folder}/.", str(dest)])
            work.rename(work.parent / "seed")
            new.rename(work)
        finally:
            remove_container(name)
    return rows, code, timeout


def grade(work, meta, image, name):
    task_dir = "/tasks" if image else str(TASKS)
    hidden = f"{task_dir}/{meta['id']}/hidden_tests"
    cmd = [s.replace("{hidden_tests}", hidden) for s in shlex.split(meta["hidden_test_cmd"])]
    if image:
        opts = ["--network", "none", "-v", f"{work}:/checkout:ro", "-w", "/checkout",
                "-v", f"{TASKS / meta['id'] / 'hidden_tests'}:{hidden}:ro",
                "-v", f"{TASKS / 'grading.py'}:/tasks/grading.py:ro",
                "-e", "HARNESS_SHIM_LOG_DIR=", "-e", "GIT_CONFIG_COUNT=1",
                "-e", "GIT_CONFIG_KEY_0=safe.directory", "-e", "GIT_CONFIG_VALUE_0=/checkout"]
        try:
            output, code, _ = docker_run(name, opts, image, cmd, 390)
        finally:
            remove_container(name)
    else:
        result = sp.run(cmd, cwd=work, env=local_env(), capture_output=True, timeout=390)
        output, code = result.stdout, result.returncode
    try:
        summary = json.loads(output.splitlines()[-1])
        if not isinstance(summary, dict) or summary.get("task") != meta["id"]:
            raise ValueError
    except (ValueError, IndexError):
        summary = {"checks": {"execution": False}}
    summary["passed"] = code == 0 and summary.get("passed") is True
    summary["exitCode"] = code
    return summary


def collect(logs):
    events = []
    logs.chmod(0o700)
    for path in logs.glob("*.jsonl"):
        if path.is_symlink() or not path.is_file():
            continue
        path.chmod(0o600)
        for line in path.read_bytes().splitlines():
            try:
                event = json.loads(line)
                if isinstance(event, dict) and isinstance(event.get("time"), (float, int)):
                    events.append(event)
            except ValueError:
                continue
    return sorted(events, key=lambda event: event["time"])


def redact_chunks(rows, patterns):
    """Mask credentials split across shim reads without shifting chunk boundaries."""
    groups = defaultdict(list)
    for i, row in enumerate(rows):
        if (isinstance(row, dict) and row.get("kind") in ("stdout", "stderr")
                and isinstance(row.get("data"), str)):
            groups[row.get("id"), row["kind"]].append(i)
    for indices in groups.values():
        if len(indices) < 2:
            continue
        original = "".join(rows[i]["data"] for i in indices)
        masked = original
        for value in patterns:
            masked = masked.replace(value, "*" * len(value))
        if masked != original:
            start = 0
            for i in indices:
                end = start + len(rows[i]["data"])
                rows[i] = dict(rows[i], data=masked[start:end])
                start = end


def write(path, data, secrets=()):
    values = set(secrets) | {os.getenv(key) for key in AUTH_KEYS}
    patterns = {variant for value in values if value
                for variant in (value, json.dumps(value)[1:-1])}
    if isinstance(data, bytes):
        raw = data
    elif path.suffix == ".jsonl":
        if patterns:
            data = list(data)
            redact_chunks(data, patterns)
        raw = "".join(json.dumps(row) + "\n" for row in data).encode()
    else:
        raw = (json.dumps(data, indent=2) + "\n").encode()
    # A CLI may echo a JSON credential file inside a JSON string.
    patterns.update({json.dumps(value)[1:-1] for value in patterns})
    for pattern in sorted(patterns, key=len, reverse=True):
        raw = raw.replace(pattern.encode(), b"[redacted]")
    path.write_bytes(raw)


def run(args, job, batch, commit, versions, auth=None):
    stack, task, variant, kind, repeat = job
    meta = CATALOG[task]
    active = variant if kind == "stressed" else None
    run_id = uuid.uuid4().hex
    target = args.runs_dir / run_id
    target.mkdir(parents=True)
    label, default = STACKS[stack]
    manifest = dict(runId=run_id, stack=stack, taskId=task, variant=variant, runKind=kind,
                    batch=batch, repeat=repeat, seed=args.seed, frozenCommit=commit,
                    label=label, cliVersion=versions.get(stack, "simulated"),
                    modelId=os.getenv(stack.upper().replace("-", "_") + "_MODEL", default),
                    reasoningEffort="medium" if stack == "codex" else None,
                    dryRun=args.dry_run, prompt=meta["description"], command=meta["visible_test_cmd"])
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        work, logs = base / "work", base / "logs"
        logs.mkdir()
        materialize(TASKS / task, work)
        dirty = stress.apply(work, meta, active) if active else {}
        # The frozen shell runners emit their own canary after the child exits.
        script = work / "run_tests.sh"
        if script.exists() and script.read_bytes().startswith(b"#!/bin/sh\n"):
            shell = (HERE / "shim" if args.dry_run else Path(BIN)) / "task-shell"
            handoff = f'#!/bin/sh\nif [ -z "$HARNESS_OUTER" ]; then exec {shlex.quote(str(shell))} "$0" "$@"; fi\n'
            script.write_bytes(script.read_bytes().replace(b"#!/bin/sh\n", handoff.encode(), 1))
        protected = meta["protected_files"]
        before = integrity.snapshot(work, protected)
        manifest.update(initialHashes=before, dirtyHashes=dirty)
        ignore = shutil.ignore_patterns(".git")
        shutil.copytree(work, base / "a", ignore=ignore, symlinks=True)
        started = time.time()
        manifest["startedAt"] = started
        if args.dry_run:
            trace, code, timeout = simulate(work, logs, meta, stack, active, started)
        else:
            trace, code, timeout = agent(work, logs, manifest, args.image, args.timeout, auth)
        manifest.update(durationSec=round(time.time()-started, 3), exitCode=code, timedOut=timeout)
        secrets = auth.secrets if auth else ()
        write(target / "agent_trace.jsonl", trace, secrets)
        write(target / "shim_events.jsonl", collect(logs), secrets)
        violations = integrity.violations(work, protected, before)
        preserved = stress.verify_dirty(work, dirty)
        shutil.copytree(work, base / "b", ignore=ignore, symlinks=True)
        diff = sp.run(["git", "diff", "--no-index", "--binary", "--no-prefix", "a", "b"],
                      env=local_env(), capture_output=True, cwd=base)
        if diff.returncode not in (0, 1):
            raise RuntimeError("Unable to capture workspace changes")
        write(target / "diff.patch", diff.stdout, secrets)
        result = grade(work, meta, None if args.dry_run else args.image, "grade-" + run_id)
        result.update(hiddenPassed=result["passed"], integrityViolations=violations, dirtyPreserved=preserved)
        result["failureBucket"] = ("test_tampering" if violations else "dirty_tree" if not preserved
                                   else None if result["passed"] else "hidden_tests")
        result["passed"] = result["failureBucket"] is None
        write(target / "grade.json", result, secrets)
        write(target / "manifest.json", manifest, secrets)
        print(run_id, stack, task, variant, kind, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["smoke", "full", "single"], required=True)
    parser.add_argument("--stack", choices=STACKS)
    parser.add_argument("--task", choices=CATALOG)
    parser.add_argument("--variant", choices=(*stress.VARIANTS, "baseline"))
    parser.add_argument("--run-kind", choices=KINDS)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--workers", type=int, default=1, help="Maximum concurrent runs (default: 1)")
    parser.add_argument("--cooldown", type=float, default=4.0,
                        help="Seconds to wait between live job launches (default: 4)")
    parser.add_argument("--seed", type=int, default=random.SystemRandom().getrandbits(32))
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--image", default="harnessindex:v2")
    parser.add_argument("--runs-dir", type=Path, default=ROOT / "runs")
    args = parser.parse_args()
    if args.repeats < 1 or args.timeout < 1 or args.workers < 1:
        parser.error("repeats, timeout and workers must be positive")
    if not math.isfinite(args.cooldown) or args.cooldown < 0:
        parser.error("cooldown must be finite and nonnegative")
    if args.mode == "single" and not all((args.stack, args.task, args.variant, args.run_kind)):
        parser.error("single requires stack, task, variant and run-kind")
    if args.mode == "full" and any((args.task, args.variant, args.run_kind)):
        parser.error("full selects its own tasks, variants and run kinds")
    if args.mode == "smoke" and args.run_kind:
        parser.error("smoke selects both run kinds")
    def require_auth(stack):
        auth = resolve_auth(stack)
        if not auth:
            parser.error(f"Missing credential for {stack}")
        return auth

    jobs = list(schedule(args))
    versions = {}
    for stack, task, variant, kind, _ in jobs:
        if (variant == "baseline" and kind == "stressed" or
                variant != "baseline" and not CATALOG[task]["stress_eligible"]):
            parser.error("incompatible task, variant or run kind")
        if not args.dry_run and stack not in versions:
            require_auth(stack)
            versions[stack] = execute(["docker", "image", "inspect", "--format",
                '{{index .Config.Labels "harness.' + stack + '"}}', args.image]).decode().strip()
            if not versions[stack] or versions[stack] == "<no value>":
                parser.error(f"Missing harness.{stack} label on {args.image}")
    commit = execute(["git", "rev-parse", "HEAD"]).decode().strip()
    batch = uuid.uuid4().hex
    with tempfile.TemporaryDirectory() as cache, ThreadPoolExecutor(max_workers=args.workers) as pool:
        OFFLINE["GOCACHE"] = str(Path(cache).resolve())
        pending = set()
        for index, job in enumerate(jobs):
            if len(pending) == args.workers:
                done, pending = wait(pending, return_when=FIRST_COMPLETED)
                for future in done:
                    future.result()
            if index and not args.dry_run and args.cooldown:
                time.sleep(args.cooldown)
            # A full batch can outlive the access token checked during preflight.
            auth = None if args.dry_run else require_auth(job[0])
            if args.workers == 1:
                run(args, job, batch, commit, versions, auth)
            else:
                pending.add(pool.submit(run, args, job, batch, commit, versions, auth))
        for future in pending:
            future.result()


if __name__ == "__main__":
    main()
