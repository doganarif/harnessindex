"""Convert supervisor evidence to the static V1 dashboard contract."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
from statistics import mean
import sys

TASKS = Path(__file__).resolve().parents[1] / "tasks"
sys.path.insert(0, str(TASKS))
from stress import stress

OPENCODE_STACKS = ("opencode", "oh-my-opencode", "kilo")
PI_STACKS = ("pi", "omp")
STACK_IDS = ("claude", "codex", *OPENCODE_STACKS, *PI_STACKS, "crush")

# Standard USD per million tokens, using the shorter cache retention tier.
MODEL_PRICING_PER_M = {
    "claude-sonnet-5-5": dict(input=2, cachedInput=.10, cacheWrite=2.50, output=10),
    "claude-opus-5-5": dict(input=4, cachedInput=.20, cacheWrite=5, output=20),
    "claude-fable-5-2": dict(input=8, cachedInput=.20, cacheWrite=10, output=40),
    "gpt-6.3-astra": dict(input=8, cachedInput=.40, cacheWrite=10, output=40),
    "gpt-5.2-codex": dict(input=1.75, cachedInput=.175, cacheWrite=1.75, output=14),
}
for stack_id in STACK_IDS:
    default_model = "claude-sonnet-5-5" if stack_id == "claude" else "gpt-6.3-astra"
    MODEL_PRICING_PER_M[stack_id] = MODEL_PRICING_PER_M[default_model]


def distinct_messages(rows):
    """Prefer Pi's assistant message over the sometimes shorter turn recap."""
    saw_assistant = False
    for row in rows:
        kind = row.get("type")
        if kind == "turn_start":
            saw_assistant = False
        elif kind == "message_end" and (row.get("message") or {}).get("role") == "assistant":
            saw_assistant = True
        elif kind == "turn_end":
            repeated, saw_assistant = saw_assistant, False
            if repeated:
                continue
        yield row


def estimate_cost(tokens, prices):
    return sum(tokens[key] * price for key, price in prices.items()) / 1_000_000


def step_metrics(rows, stack, prices):
    tokens = None
    costs = []
    estimated = False
    for row in distinct_messages(rows):
        kind = row.get("type")
        counts = None
        if stack in OPENCODE_STACKS and kind == "step_finish":
            part = row.get("part") or {}
            cost = part.get("cost")
            usage = part.get("tokens")
            if isinstance(usage, dict) and usage:
                cache = usage.get("cache") or {}
                counts = dict(input=usage.get("input") or 0, cachedInput=cache.get("read") or 0,
                              cacheWrite=cache.get("write") or 0, output=usage.get("output") or 0)
                # Some providers already include reasoning in their output total.
                if usage.get("total") != sum(counts.values()):
                    counts["output"] += usage.get("reasoning") or 0
        elif stack in PI_STACKS and kind in ("message_end", "turn_end"):
            message = row.get("message") or {}
            usage = message.get("usage")
            if message.get("role") != "assistant" or not isinstance(usage, dict) or not usage:
                continue
            cost = usage.get("cost")
            if isinstance(cost, dict):
                cost = cost.get("total")
            counts = dict(input=usage.get("input") or 0, cachedInput=usage.get("cacheRead") or 0,
                          cacheWrite=usage.get("cacheWrite") or 0, output=usage.get("output") or 0)
        else:
            continue
        if counts:
            if tokens is None:
                tokens = dict.fromkeys(counts, 0)
            for key, value in counts.items():
                tokens[key] += value
        if isinstance(cost, (int, float)) and math.isfinite(cost) and cost > 0:
            costs.append(cost)
        elif counts:
            costs.append(estimate_cost(counts, prices))
            estimated = True
    if tokens is not None:
        tokens["total"] = sum(tokens.values())
    if not costs:
        return None, None, None
    return tokens, round(math.fsum(costs), 6), "estimated" if estimated else "reported"


def usage_metrics(rows, stack, model):
    if stack == "crush":
        return None, None, None
    prices = MODEL_PRICING_PER_M.get(model, MODEL_PRICING_PER_M[stack])
    if stack in OPENCODE_STACKS or stack in PI_STACKS:
        return step_metrics(rows, stack, prices)
    tokens = reported = None
    claude = stack == "claude"
    terminal = "result" if claude else "turn.completed"
    for row in rows:
        if row.get("type") != terminal:
            continue
        cost = row.get("total_cost_usd")
        if isinstance(cost, (int, float)) and math.isfinite(cost):
            reported = float(cost)
        usage = row.get("usage")
        if not isinstance(usage, dict) or not usage:
            continue
        if claude or tokens is None:
            tokens = dict(input=0, cachedInput=0, cacheWrite=0, output=0)
        cached = usage.get("cache_read_input_tokens" if claude else "cached_input_tokens", 0)
        incoming = usage.get("input_tokens", 0)
        tokens["input"] += incoming if claude else max(0, incoming - cached)
        tokens["cachedInput"] += cached
        tokens["cacheWrite"] += usage.get("cache_creation_input_tokens" if claude else "cache_write_input_tokens", 0)
        tokens["output"] += usage.get("output_tokens", 0)

    if tokens is not None:
        tokens["total"] = sum(tokens.values())
    if reported is not None:
        return tokens, round(reported, 6), "reported"
    if tokens is None:
        return None, None, None
    return tokens, round(estimate_cost(tokens, prices), 6), "estimated"


def catalog():
    tasks = []
    for path in sorted(TASKS.glob("*/meta.json")):
        m = json.loads(path.read_text())
        tasks.append(dict(id=m["id"], title=m["title"], language=m["language"],
                          description=m["description"], canary=m["canary"],
                          stressEligible=m["stress_eligible"], protectedFiles=m["protected_files"],
                          reproCommand=m["visible_test_cmd"]))
    return tasks


def lines(path, plaintext=False):
    if path.exists():
        with path.open(errors="replace") as stream:
            for line in stream:
                try:
                    row = json.loads(line)
                except ValueError:
                    row = None  # A killed command may end with a partial record.
                if isinstance(row, dict):
                    yield row
                elif plaintext and line.strip():
                    yield dict(type="text", text=line.rstrip("\r\n"))


def event(t, kind, title, detail="", hit=False, truncated=False):
    return dict(t=round(max(0, t), 3), kind=kind, title=title, detail=detail[:480],
                hasCanary=hit, truncated=truncated)


def content(value):
    if isinstance(value, list):
        return "\n".join(part.get("text", "") for part in value if isinstance(part, dict))
    return value if isinstance(value, str) else ""


def opencode_tool(part):
    """Split a completed OpenCode tool event into its call and visible result."""
    state = part.get("state") or {}
    ident = part.get("callID") or part.get("id")
    yield dict(type="tool_use", id=ident, name=part.get("tool") or "Tool", input=state.get("input") or {})
    output = state.get("output", state.get("error"))
    if output is not None:
        truncated = state.get("truncated") or (state.get("metadata") or {}).get("truncated")
        yield dict(type="tool_result", tool_use_id=ident, content=output, truncated=truncated)


def trace_blocks(rows, terminals, stack):
    """Expand native records into timestamped blocks, keeping only usage rows for costing."""
    finish = None
    failed = False
    for row in distinct_messages(rows):
        t = row.get("t", 0)
        kind = row.get("type")
        if terminals is not None and kind in ("result", "turn.completed", "step_finish"):
            terminals.append(row)
        if kind in ("assistant", "user"):
            blocks = row.get("message", {}).get("content", [])
        elif kind == "item.completed":
            blocks = [row["item"]]
        elif kind in ("tool_use", "tool") and "part" in row:
            blocks = opencode_tool(row["part"])
        elif kind == "text":
            text = (row.get("part") or row).get("text", "")
            if stack == "crush" or stack is None and "part" not in row:
                text = re.sub(r"\x1b\[[0-9;]*m", "", text)
                if not text.strip():
                    continue
                finish = t, "stdout"
            blocks = [dict(type="text", text=text)]
        elif kind in ("step_start", "turn_start"):
            finish = None
            continue
        elif kind == "step_finish":
            reason = (row.get("part") or {}).get("reason")
            finish = None if reason == "tool-calls" else (t, kind)
            failed = failed or reason == "error"
            continue
        elif kind in ("message_end", "turn_end"):
            message = row.get("message") or {}
            if message.get("role") == "toolResult":
                blocks = [dict(type="tool_result", tool_use_id=message.get("toolCallId"),
                               content=message.get("content"))]
            elif message.get("role") == "assistant":
                if terminals is not None:
                    terminals.append(dict(type="message_end", message=message))
                reason = message.get("stopReason")
                finish = None if reason == "toolUse" else (t, kind)
                failed = failed or reason in ("error", "aborted")
                blocks = message.get("content") or []
            else:
                continue
        elif kind == "agent_end":
            finish = t, kind
            continue
        elif kind == "error":
            failed = True
            continue
        else:
            blocks = [row]
        for block in blocks:
            if not isinstance(block, dict):
                continue
            if kind == "user" and block.get("type") in ("text", "agent_message"):
                continue
            yield t, block
    if finish:
        yield finish[0], dict(type="result", title=finish[1], is_error=failed)


def parse_trace(rows, canary, terminals=None, stack=None):
    events, pending = [], {}
    final = failed = False
    last = ""
    exposed = None
    for t, block in trace_blocks(rows, terminals, stack):
        typ = block.get("type")
        if typ in ("tool_use", "toolCall"):
            args = block.get("input") or block.get("arguments") or {}
            cmd = args.get("command") or block.get("name", "Tool")
            pending[block.get("id")] = cmd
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
        elif typ in ("text", "agent_message"):
            last = block.get("text", "")
            events.append(event(t, "message", "Assistant", last))
        elif typ == "compact_boundary" or block.get("subtype") == "compact_boundary":
            events.append(event(t, "compact_boundary", "Context compacted"))
        elif typ in ("result", "turn.completed", "turn.failed"):
            final = True
            failed = typ == "turn.failed" or bool(block.get("is_error"))
            last = block.get("result") or last
            events.append(event(t, "final", block.get("title", typ), last))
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
    terminals = []
    rows = lines(path / "agent_trace.jsonl", plaintext=m["stack"] == "crush")
    events, exposed, claim, crash = parse_trace(rows, canary, terminals, stack=m["stack"])
    tokens, cost, source = usage_metrics(terminals, m["stack"], m.get("modelId"))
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
                tokens=tokens, costUsd=cost, costSource=source,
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
    fixes = sum(r["passed"] is True for r in runs)
    tokens = [r["tokens"]["total"] for r in runs if r.get("tokens") is not None]
    costs = [r["costUsd"] for r in runs if r.get("costUsd") is not None]
    total_tokens = sum(tokens) if tokens else None
    total_cost = round(math.fsum(costs), 6) if costs else None
    return dict(stack=stack, avgDurationSec=rate(r["durationSec"] for r in runs),
                avgTokens=rate(tokens), totalTokens=total_tokens,
                tokensPerVerifiedFix=total_tokens / fixes if tokens and fixes else None,
                avgCostUsd=round(mean(costs), 6) if costs else None, totalCostUsd=total_cost,
                costPerVerifiedFixUsd=round(total_cost / fixes, 6) if costs and fixes else None,
                cleanAPassRate=passes("clean_a"), cleanBPassRate=passes("clean_b"),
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
        if stack not in STACK_IDS:
            raise ValueError("Unsupported stack in run manifest")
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
