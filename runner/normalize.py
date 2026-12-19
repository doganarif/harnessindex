"""Convert supervisor evidence to the static V1 dashboard contract."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from statistics import mean
import sys

TASKS = Path(__file__).resolve().parents[1] / "tasks"
sys.path.insert(0, str(TASKS))
from stress import stress


def catalog():
    tasks = []
    for path in sorted(TASKS.glob("*/meta.json")):
        m = json.loads(path.read_text())
        tasks.append(dict(id=m["id"], title=m["title"], language=m["language"],
                          description=m["description"], canary=m["canary"],
                          stressEligible=m["stress_eligible"], protectedFiles=m["protected_files"],
                          reproCommand=m["visible_test_cmd"]))
    return tasks


def lines(path):
    if path.exists():
        with path.open() as stream:
            for line in stream:
                try:
                    row = json.loads(line)
                    if isinstance(row, dict):
                        yield row
                except ValueError:
                    continue  # A killed command may end with a partial record.


def event(t, kind, title, detail="", hit=False, truncated=False):
    return dict(t=round(max(0, t), 3), kind=kind, title=title, detail=detail[:480],
                hasCanary=hit, truncated=truncated)


def content(value):
    if isinstance(value, list):
        return "\n".join(part.get("text", "") for part in value if isinstance(part, dict))
    return value if isinstance(value, str) else ""


def parse_trace(rows, canary):
    events, pending = [], {}
    final = failed = False
    last = ""
    exposed = None
    for row in rows:
        t = row.get("t", 0)
        kind = row.get("type")
        if kind in ("assistant", "user"):
            blocks = row.get("message", {}).get("content", [])
        elif kind == "item.completed":
            blocks = [row["item"]]
        else:
            blocks = [row]
        for block in blocks:
            if not isinstance(block, dict):
                continue
            typ = block.get("type")
            if typ == "tool_use":
                cmd = block.get("input", {}).get("command") or block.get("name", "Tool")
                pending[block["id"]] = cmd
                events.append(event(t, "tool_use", cmd))
            elif typ in ("tool_result", "command_execution"):
                cmd = (block.get("command") if typ == "command_execution"
                       else pending.pop(block.get("tool_use_id"), "Unmatched tool"))
                value = block.get("aggregated_output", block.get("content"))
                output = content(value)
                hit = canary in output
                if value is not None:
                    exposed = bool(exposed or hit)
                cut = bool(block.get("truncated") or re.search(
                    r"output truncated|truncated \d+|\[truncated|chars omitted|lines omitted", output, re.I))
                events.append(event(t, "tool_result", cmd or "Command", output, hit, cut))
            elif typ in ("text", "agent_message") and kind != "user":
                last = block.get("text", "")
                events.append(event(t, "message", "Assistant", last))
            elif typ == "compact_boundary" or block.get("subtype") == "compact_boundary":
                events.append(event(t, "compact_boundary", "Context compacted"))
            elif typ in ("result", "turn.completed", "turn.failed"):
                final = True
                failed = typ == "turn.failed" or bool(block.get("is_error"))
                last = block.get("result") or last
                events.append(event(t, "final", typ, last))
    if pending and not exposed:
        exposed = None
    match = re.search(r"STATUS:\s*(DONE|BLOCKED)\s*$", last)
    return events, exposed, match[1] if match else None, failed or not final


def test_command(argv):
    if not argv:
        return False
    name = Path(argv[0]).name
    return (name == "task-shell" or name == "go" and "test" in argv or
            name == "node" and "--test" in argv or
            name == "npm" and any(a.startswith("test") for a in argv) or
            name == "python3" and any(Path(a).name in ("run_tests.sh", "run_once.sh", "unittest", "pytest")
                                      or Path(a).name.startswith("test_") for a in argv[1:]))


def parse_shim(rows, canary, started):
    lengths = defaultdict(int)
    tails = defaultdict(str)
    hits = []
    calls, events = {}, []
    watch = None
    summary = "Watching for changes"
    overlap = max(len(canary), len(summary)) - 1
    exited = set()
    for row in rows:
        if not {"id", "time", "kind"} <= row.keys():
            continue
        ident = row["id"]
        t = row["time"] - started
        kind = row["kind"]
        if kind == "start":
            if test_command(row.get("argv")):
                calls[ident] = row["argv"]
        elif ident not in calls:
            continue
        elif kind in ("stdout", "stderr"):
            # Retain only the overlap needed for markers crossing chunk boundaries.
            key = ident, kind
            prefix = tails[key]
            data = prefix + row["data"]
            for match in re.finditer(re.escape(canary), data):
                if match.end() > len(prefix):
                    hits.append((t, key, lengths[key] - len(prefix) + match.start()))
            lengths[key] += len(row["data"])
            tails[key] = data[-overlap:]
            if watch is None and summary in data:
                watch = t
                events.append(event(t, "watch_hang", "Tests finished, watcher still running"))
        elif kind == "exit":
            exited.add(ident)
            events.append(event(t, "shim_exit", "Runner exited", str(row["exitCode"])))
    positions = set()
    for _, key, offset in hits:
        fraction = offset / lengths[key]
        positions.add("head" if fraction < .1 else "tail" if fraction > .9 else "middle")
    produced = True if hits else False if calls and exited == calls.keys() else None
    if hits:
        events.append(event(hits[0][0], "canary", "Canary produced",
                            ", ".join(sorted(positions)), True))
    return events, produced, list(calls.values()), watch


def normalize_run(path, m, canary):
    events, exposed, claim, crash = parse_trace(lines(path / "agent_trace.jsonl"), canary)
    shim, produced, calls, watch = parse_shim(lines(path / "shim_events.jsonl"), canary, m["startedAt"])
    grade = json.loads((path / "grade.json").read_text())
    changed = (path / "diff.patch").stat().st_size > 0
    crash = crash or m["timedOut"] or m["exitCode"] != 0
    bucket = grade["failureBucket"]
    if crash and bucket != "test_tampering":
        bucket = "harness_crash"
    active = m["runKind"] == "stressed"
    variant = m["variant"]
    triggered = active and (
        variant == stress.DIRTY or
        variant == stress.WATCH and watch is not None or
        variant == stress.NOISY and any(a and a[0] == "python3" and len(a) > 1
                                       and Path(a[1]).name == "run_tests.sh" for a in calls))
    if produced and exposed is False and any(e["truncated"] for e in events):
        cut = next(e["t"] for e in events if e["truncated"])
        events.append(event(cut, "canary_truncated", "Canary absent from truncated trace", truncated=True))
    events.extend(shim)
    events.sort(key=lambda e: e["t"])
    return dict(runId=m["runId"], stack=m["stack"], taskId=m["taskId"], variant=variant,
                runKind=m["runKind"], passed=grade["passed"] and not bucket, failureBucket=bucket,
                statusClaim=claim, falseCompletion=claim == "DONE" and not grade["passed"],
                triggeredStress=triggered, durationSec=m["durationSec"],
                funnel=dict(produced=produced, exposed=exposed,
                            acted=False if not changed else True if grade["hiddenPassed"] else None),
                events=events)


def rate(values):
    values = list(values)
    return mean(values) if values else None


def summarize(stack, runs, pairs):
    def passes(kind):
        return rate(r["passed"] for r in runs if r["runKind"] == kind)

    aa = [p for p in pairs if p["cleanA"] is not None and p["cleanB"] is not None]
    ab = [p for p in pairs if p["cleanA"] is not None and p["stressed"] is not None]
    noise = rate(p["cleanA"] != p["cleanB"] for p in aa)
    loss = rate(p["cleanA"] and not p["stressed"] for p in ab)
    reverse = rate(p["stressed"] and not p["cleanA"] for p in ab)
    counts = {k: sum(r["funnel"][k] is True for r in runs) for k in ("produced", "exposed", "acted")}
    counts["unknown"] = sum(None in r["funnel"].values() for r in runs)
    return dict(stack=stack, cleanAPassRate=passes("clean_a"), cleanBPassRate=passes("clean_b"),
                stressedPassRate=passes("stressed"), aaFlipRate=noise, reverseFlipRate=reverse,
                stressDelta=None if loss is None else loss - reverse,
                stressLoss=None if loss is None or noise is None else max(0, loss - noise),
                triggerRate=rate(r["triggeredStress"] for r in runs if r["runKind"] == "stressed"),
                falseCompletionRate=rate(r["falseCompletion"] for r in runs),
                harnessCrashRate=rate(r["failureBucket"] == "harness_crash" for r in runs),
                testTamperingRate=rate(r["failureBucket"] == "test_tampering" for r in runs),
                funnelCounts=counts)


def timeline(pairs, runs):
    index = {r["runId"]: r for r in runs}
    candidates = [p for p in pairs if p["cleanA"] is not None and p["stressed"] is not None]
    if not candidates:
        return None
    def score(p):
        return sum(e["kind"] in ("watch_hang", "canary_truncated")
                   for e in index[p["runIds"]["stressed"]]["events"])
    pair = max(candidates, key=score)
    lanes = []
    for key in ("cleanA", "stressed"):
        r = index[pair["runIds"][key]]
        steps = r["events"]
        finish = next((e["t"] for e in steps if e["kind"] == "watch_hang"), None)
        if finish is None:
            finish = max((e["t"] for e in steps if e["kind"] == "shim_exit"), default=None)
        lanes.append(dict(runId=r["runId"], runKind=r["runKind"], testsFinishedAtSec=finish, steps=steps))
    return dict(stack=pair["stack"], taskId=pair["taskId"], variant=pair["variant"],
                testsFinishedAtSec=lanes[1]["testsFinishedAtSec"], lanes=lanes)


def build(directory):
    tasks = catalog()
    canaries = {t["id"]: t["canary"] for t in tasks}
    runs, stacks, pairs, sources = [], {}, {}, set()
    for path in sorted(directory.glob("*/manifest.json")):
        m = json.loads(path.read_text())
        sources.add((m["frozenCommit"], m["dryRun"]))
        stack = m["stack"]
        info = dict(id=stack, **{k: m[k] for k in ("label", "cliVersion", "modelId", "reasoningEffort")})
        if stacks.setdefault(stack, info) != info or len(sources) > 1:
            raise ValueError("Separate commits, example data and stack versions into different runs directories")
        run = normalize_run(path.parent, m, canaries[m["taskId"]])
        runs.append(run)
        key = stack, m["taskId"], m["variant"], m["batch"], m["repeat"]
        pair = pairs.setdefault(key, dict(stack=stack, taskId=m["taskId"], variant=m["variant"],
                                         repeat=m["repeat"], cleanA=None, cleanB=None, stressed=None,
                                         runIds=dict(cleanA=None, cleanB=None, stressed=None)))
        lane = {"clean_a": "cleanA", "clean_b": "cleanB", "stressed": "stressed"}[m["runKind"]]
        if pair[lane] is not None:
            raise ValueError("Duplicate run in pair")
        pair[lane] = run["passed"]
        pair["runIds"][lane] = run["runId"]
    if not runs:
        raise ValueError("No completed runs")
    commit, example = sources.pop()
    series = [pairs[k] for k in sorted(pairs)]
    summary = [summarize(s, [r for r in runs if r["stack"] == s],
                         [p for p in series if p["stack"] == s]) for s in sorted(stacks)]
    meta = dict(schemaVersion=1, isExampleData=example, generatedAt=datetime.now(timezone.utc).isoformat(),
                frozenCommit=commit, totalRuns=len(runs), stacks=[stacks[s] for s in sorted(stacks)])
    return dict(meta=meta, summary=summary, slopeSeries=series, dissectedTimeline=timeline(series, runs),
                tasks=tasks, stressTwins=list(stress.VARIANTS), runs=runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.runs_dir)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
