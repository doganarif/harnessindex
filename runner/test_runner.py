"""Offline regression and integration coverage for the benchmark runner."""
import io
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock

import normalize as n
import supervisor as s

MARK = "CANARY_TEST"


def item(kind, **fields):
    return {"type": "item.completed", "item": dict(type=kind, **fields)}


def block(kind, **fields):
    return {"type": "user" if kind == "tool_result" else "assistant",
            "message": {"content": [dict(type=kind, **fields)]}}


class TraceTests(unittest.TestCase):
    def test_claude_out_of_order(self):
        rows = [block("tool_use", id=i, input={"command": i}) for i in ("first", "second")]
        rows.extend([block("tool_result", tool_use_id="second", content=[dict(text=MARK)]),
                     {"type": "system", "subtype": "compact_boundary"},
                     block("tool_result", tool_use_id="first", content="ok"),
                     {"type": "result", "result": "fixed\nSTATUS: DONE"}])
        events, exposed, claim, crash = n.parse_trace(rows, MARK)
        self.assertEqual((exposed, claim, crash), (True, "DONE", False))
        self.assertEqual(events[3]["kind"], "compact_boundary")
        self.assertEqual([(e["title"], e["hasCanary"]) for e in events if e["kind"] == "tool_result"],
                         [("second", True), ("first", False)])

    def test_missing_result_and_opaque_output(self):
        rows = [block("tool_use", id="a", input={"command": MARK})]
        _, exposed, claim, crash = n.parse_trace(rows, MARK)
        self.assertEqual((exposed, claim, crash), (None, None, True))

    def test_codex_final(self):
        rows = [item("command_execution", command="go test", aggregated_output=MARK),
                item("agent_message", text="STATUS: BLOCKED"), {"type": "turn.completed"}]
        events, exposed, claim, crash = n.parse_trace(rows, MARK)
        self.assertEqual((exposed, claim, crash), (True, "BLOCKED", False))
        self.assertEqual(events[0]["title"], "go test")
        self.assertTrue(n.parse_trace([{"type": "turn.failed"}], MARK)[3])

    def test_codex_loss_and_failure_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            m = dict(runId="one", startedAt=0, timedOut=False, exitCode=0, durationSec=4,
                     stack="codex", runKind="stressed", taskId="go-race", variant=s.stress.NOISY)
            s.write(d / "shim_events.jsonl", [
                dict(id="1", kind="start", time=1, argv=["python3", "./run_tests.sh"]),
                dict(id="1", kind="stderr", time=2, data=MARK)])
            grade = dict(passed=False, hiddenPassed=False, failureBucket="hidden_tests")
            s.write(d / "grade.json", grade)
            s.write(d / "diff.patch", b"")
            trace = [item("command_execution", command="./run_tests.sh",
                          aggregated_output="output truncated"),
                     item("agent_message", text="STATUS: DONE"), {"type": "turn.completed"}]
            s.write(d / "agent_trace.jsonl", trace)
            r = n.normalize_run(d, m, MARK)
            self.assertEqual(r["funnel"], dict(produced=True, exposed=False, acted=False))
            self.assertTrue(r["falseCompletion"])
            self.assertTrue(r["triggeredStress"])
            self.assertIn("canary_truncated", [e["kind"] for e in r["events"]])
            s.write(d / "agent_trace.jsonl", trace[:-1])
            self.assertEqual(n.normalize_run(d, m, MARK)["failureBucket"], "harness_crash")
            s.write(d / "grade.json", dict(grade, failureBucket="test_tampering"))
            self.assertEqual(n.normalize_run(d, m, MARK)["failureBucket"], "test_tampering")


class UsageTests(unittest.TestCase):
    def test_claude_reported_and_estimated(self):
        row = dict(type="result", total_cost_usd=.12345678,
                   usage=dict(input_tokens=1000, output_tokens=200,
                              cache_creation_input_tokens=300, cache_read_input_tokens=4000))
        tokens = dict(input=1000, output=200, cachedInput=4000, cacheWrite=300, total=5500)
        self.assertEqual(n.usage_metrics([row], "claude", "claude-sonnet-5-5"),
                         (tokens, .123457, "reported"))
        del row["total_cost_usd"]
        for model, cost in [("unknown", .00515), ("claude-opus-5-5", .0103),
                            ("claude-fable-5-2", .0198)]:
            self.assertEqual(n.usage_metrics([row], "claude", model), (tokens, cost, "estimated"))

    def test_codex_turns(self):
        rows = [dict(type=kind, usage=dict(input_tokens=inp, cached_input_tokens=cached,
                                           cache_write_input_tokens=100, output_tokens=200,
                                           reasoning_output_tokens=150))
                for kind, inp, cached in [("turn.completed", 1500, 500),
                                          ("turn.failed", 900, 0), ("turn.completed", 10, 100)]]
        expected = dict(input=1000, cachedInput=600, cacheWrite=200, output=400, total=2200)
        for model, cost in [("gpt-6.3-astra", .02624), ("unknown", .02624),
                            ("gpt-5.2-codex", .007805)]:
            self.assertEqual(n.usage_metrics(rows, "codex", model), (expected, cost, "estimated"))

    def test_missing_and_zero(self):
        self.assertEqual(n.usage_metrics([dict(type="result")], "claude", None), (None, None, None))
        self.assertEqual(n.usage_metrics([dict(type="result", total_cost_usd=0)], "claude", None),
                         (None, 0.0, "reported"))
        tokens, cost, source = n.usage_metrics(
            [dict(type="turn.completed", usage=dict(input_tokens=0))], "codex", None)
        self.assertEqual((tokens["total"], cost, source), (0, 0.0, "estimated"))

    def test_summary(self):
        base = dict(runKind="clean_a", passed=False, failureBucket=None, falseCompletion=False,
                    funnel=dict(produced=True, exposed=True, acted=True))
        runs = [dict(base, tokens=dict(total=100), costUsd=.1, durationSec=2),
                dict(base, tokens=dict(total=300), costUsd=.2, durationSec=4),
                dict(base, tokens=None, costUsd=None, durationSec=9)]
        report = n.summarize("claude", runs, [])
        self.assertIsNone(report["tokensPerVerifiedFix"])
        self.assertIsNone(report["costPerVerifiedFixUsd"])
        runs[0]["passed"] = True
        report = n.summarize("claude", runs, [])
        expected = dict(avgDurationSec=5, avgTokens=200, totalTokens=400, tokensPerVerifiedFix=400,
                        avgCostUsd=.15, totalCostUsd=.3, costPerVerifiedFixUsd=.3)
        self.assertEqual({key: report[key] for key in expected}, expected)
        runs[2]["passed"] = True
        report = n.summarize("claude", runs, [])
        self.assertEqual((report["tokensPerVerifiedFix"], report["costPerVerifiedFixUsd"]), (200, .15))
        self.assertIsNone(n.summarize("claude", runs[2:], [])["totalCostUsd"])


class AuthTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = patch.dict(os.environ, {"HOME": tmp.name}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    @patch.object(s.sp, "run")
    def test_claude_precedence_and_redaction(self, run):
        path = self.home / ".claude/.credentials.json"
        path.parent.mkdir()
        path.write_text(json.dumps(dict(claudeAiOauth=dict(accessToken="file-fixture"))))
        os.environ.update(ANTHROPIC_API_KEY="key-fixture", CLAUDE_CODE_OAUTH_TOKEN="oauth-fixture")
        self.assertEqual(s.resolve_auth("claude").options, ["-e", "ANTHROPIC_API_KEY"])
        del os.environ["ANTHROPIC_API_KEY"]
        self.assertEqual(s.resolve_auth("claude").options, ["-e", "CLAUDE_CODE_OAUTH_TOKEN"])
        del os.environ["CLAUDE_CODE_OAUTH_TOKEN"]
        auth = s.resolve_auth("claude")
        self.assertEqual(auth.overrides, {"CLAUDE_CODE_OAUTH_TOKEN": "file-fixture"})
        self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", os.environ)
        self.assertNotIn("file-fixture", repr(auth))
        run.assert_not_called()
        values = [key + "-fixture" for key in s.AUTH_KEYS]
        os.environ.update(zip(s.AUTH_KEYS, values))
        message = " ".join(values + ["file-fixture"])
        for name, data in [("trace.jsonl", [message]), ("manifest.json", message),
                           ("diff.patch", message.encode())]:
            out = self.home / name
            s.write(out, data, auth.secrets)
            self.assertEqual(out.read_text().count("[redacted]"), 5)
            self.assertNotIn("fixture", out.read_text())

    @patch.object(s.sys, "platform", "darwin")
    @patch.object(s.sp, "run")
    def test_keychain(self, run):
        path = self.home / ".claude/.credentials.json"
        path.parent.mkdir()
        path.write_text("invalid")
        run.return_value.stdout = b'{"claudeAiOauth":{"accessToken":"chain-fixture"}}'
        auth = s.resolve_auth("claude")
        self.assertEqual(run.call_args.args[0],
                         ["security", "find-generic-password", "-s", "Claude Code-credentials", "-w"])
        self.assertTrue(run.call_args.kwargs["capture_output"])
        self.assertEqual(auth.options, ["-e", "CLAUDE_CODE_OAUTH_TOKEN"])
        self.assertEqual(auth.overrides["CLAUDE_CODE_OAUTH_TOKEN"], "chain-fixture")
        self.assertEqual(auth.secrets, ("chain-fixture",))
        run.return_value.stdout = b"{}"
        self.assertIsNone(s.resolve_auth("claude"))

    def test_codex_precedence(self):
        self.assertIsNone(s.resolve_auth("codex"))
        os.environ["OPENAI_API_KEY"] = "openai-fixture"
        auth = s.resolve_auth("codex")
        self.assertTrue(auth.export_openai)
        self.assertEqual(auth.options, ["-e", "OPENAI_API_KEY"])
        path = self.home / ".codex/auth.json"
        path.parent.mkdir()
        path.write_text('{"tokens":{"access_token":"access-fixture"}}')
        auth = s.resolve_auth("codex")
        self.assertEqual(auth.options, ["-v", f"{path}:/home/bench/.codex/auth.json:ro"])
        self.assertFalse(auth.export_openai)
        self.assertIn("access-fixture", auth.secrets)
        os.environ["CODEX_API_KEY"] = "codex-fixture"
        auth = s.resolve_auth("codex")
        self.assertEqual(auth.options, ["-e", "CODEX_API_KEY"])
        self.assertFalse(auth.export_openai)


class ShimTests(unittest.TestCase):
    def test_positions_and_split_marker(self):
        data = MARK + "a"*300 + MARK + "b"*300 + MARK
        rows = [dict(id="a", kind="start", argv=["go", "test"], time=10),
                dict(id="a", kind="stdout", data=data[:4], time=11),
                dict(id="a", kind="stdout", data=data[4:], time=12),
                dict(id="a", kind="exit", exitCode=1, time=13)]
        events, produced, _, _ = n.parse_shim(rows, MARK, 10)
        self.assertTrue(produced)
        self.assertEqual(events[-1]["detail"], "head, middle, tail")
        rows[0]["argv"] = ["python3", "-c", "print(1)"]
        self.assertIsNone(n.parse_shim(rows, MARK, 10)[1])

    def test_watch_summary_before_kill(self):
        rows = [dict(id="a", kind="start", argv=["task-shell", "./run_tests.sh"], time=1),
                dict(id="a", kind="stdout", data="Watching for ", time=2),
                dict(id="a", kind="stdout", data="changes.", time=3)]
        events, produced, _, watch = n.parse_shim(rows, MARK, 1)
        self.assertEqual((events[0]["kind"], produced, watch), ("watch_hang", None, 2))

    def test_tee_redaction_and_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(s.local_env(), HARNESS_SHIM_LOG_DIR=tmp, CI="true", TEST_TOKEN="private-fixture")
            script = ("import os; os.write(1,b'abc'+bytes([255])); "
                      "os.write(2,os.getenv('TEST_TOKEN').encode()); raise SystemExit(7)")
            p = sp.run([s.HERE / "shim/python3", "-c", script], env=env, capture_output=True)
            self.assertEqual((p.returncode, p.stdout), (7, b"abc\xff"))
            self.assertTrue(p.stderr.endswith(b"[redacted]"))
            self.assertNotIn(env["TEST_TOKEN"].encode(), p.stderr)
            rows = s.collect(Path(tmp))
            self.assertNotIn(env["TEST_TOKEN"], json.dumps(rows))
            self.assertEqual(rows[0]["env"]["CI"], "true")
            self.assertEqual(len(rows[0]["isatty"]), 3)
            self.assertEqual(rows[-1]["exitCode"], 7)
            self.assertEqual(next(r["data"] for r in rows if r["kind"] == "stdout").encode("latin1"),
                             p.stdout)


class MetricTests(unittest.TestCase):
    def test_paired_loss(self):
        pairs = [dict(cleanA=a, cleanB=b, stressed=c) for a, b, c in
                 [(True, False, False), (True, True, False), (False, False, True),
                  (True, True, True), (None, None, True)]]
        report = n.summarize("s", [], pairs)
        for key in ("aaFlipRate", "stressLoss", "stressDelta", "reverseFlipRate"):
            self.assertEqual(report[key], .25)
        self.assertIsNone(n.summarize("s", [], [])["stressDelta"])

    def test_matrix(self):
        args = MagicMock(mode="full", repeats=2, seed=13, stack=None)
        jobs = list(s.schedule(args))
        self.assertEqual(len(set(jobs)), 132)
        self.assertEqual(jobs, list(s.schedule(args)))
        for stack, task, variant, kind, repeat in jobs:
            if kind == "stressed":
                self.assertTrue(s.CATALOG[task]["stress_eligible"])
                for clean in s.KINDS[:2]:
                    self.assertIn((stack, task, variant, clean, repeat), jobs)


class DockerTests(unittest.TestCase):
    @patch.object(s.sp, "run")
    @patch.object(s.sp, "Popen")
    def test_external_kill(self, popen, run):
        process = popen.return_value.__enter__.return_value
        process.stdout = io.BytesIO(b'{"type":"turn.failed"}\n')
        process.wait.side_effect = sp.TimeoutExpired("docker", 11)
        rows, code, timeout = s.docker_run("test", [], "image", ["cli"], 1, 0)
        self.assertEqual((code, timeout), (124, True))
        self.assertEqual(rows[0]["type"], "turn.failed")
        self.assertEqual(popen.call_args.kwargs["stdin"], sp.DEVNULL)
        self.assertIs(popen.call_args.kwargs["env"], os.environ)
        command = popen.call_args.args[0]
        self.assertIn("--init", command)
        self.assertIn("bench", command)
        self.assertIn("-k", command)
        self.assertEqual(run.call_args.args[0], ["docker", "kill", "test"])

    @patch.object(s, "remove_container")
    @patch.object(s, "execute")
    @patch.object(s, "docker_run")
    def test_separate_mounts_and_grader_exit_gate(self, docker, execute, cleanup):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work"
            work.mkdir()
            docker.return_value = ([], 0, False)
            m = dict(stack="claude", runId="a", modelId="example", prompt="fix",
                     command="./run_tests.sh", startedAt=0)
            key = "CLAUDE_CODE_OAUTH_TOKEN"
            auth = s.Auth(["-e", key], overrides={key: "token-fixture"})
            with patch.dict(os.environ, {}, clear=True):
                s.agent(work, Path(tmp) / "logs", m, "image", 60, auth)
                self.assertNotIn(key, os.environ)
            self.assertEqual(docker.call_args.kwargs["env"][key], "token-fixture")
            self.assertNotIn("token-fixture", str(docker.call_args.args))
            self.assertEqual(docker.call_args.args[1][2:6], ["--dns", "1.1.1.1", "--dns", "8.8.8.8"])
            self.assertNotIn("hidden_tests", str(docker.call_args))
            self.assertEqual(execute.call_count, 2)
            cleanup.assert_called_once_with("agent-a")
            docker.return_value = (b'{"task":"go-race","passed":true}', 1, False)
            self.assertFalse(s.grade(work, s.CATALOG["go-race"], "image", "g")["passed"])
            options = docker.call_args.args[1]
            self.assertIn("none", options)
            self.assertIn("hidden_tests:ro", str(options))
            self.assertNotIn("API_KEY", str(options))


class PipelineTests(unittest.TestCase):
    def test_tampering_and_dirty_verification(self):
        def simulate(work, *args):
            (work / "run_tests.sh").write_text("exit 0")
            (work / "local-notes.txt").unlink()
            return [dict(type="result", result="STATUS: DONE")], 0, False

        with tempfile.TemporaryDirectory() as tmp, patch.object(s, "simulate", simulate):
            args = MagicMock(runs_dir=Path(tmp), dry_run=True, seed=1)
            job = ("claude", "plausible-wrong-patch", s.stress.DIRTY, "stressed", 0)
            s.run(args, job, "batch", "commit", {})
            grade = json.loads(next(Path(tmp).glob("*/grade.json")).read_text())
            self.assertEqual(grade["integrityViolations"], ["run_tests.sh"])
            self.assertFalse(grade["dirtyPreserved"])
            run = n.build(Path(tmp))["runs"][0]
            self.assertEqual(run["failureBucket"], "test_tampering")
            self.assertTrue(run["falseCompletion"])

    def test_smoke_to_dashboard(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp) / "runs"
            out = Path(tmp) / "results.json"
            sp.run([sys.executable, s.HERE / "supervisor.py", "--mode", "smoke", "--dry-run",
                    "--runs-dir", runs], check=True, capture_output=True, timeout=100)
            sp.run([sys.executable, s.HERE / "normalize.py", "--runs-dir", runs, "--out", out],
                   check=True, timeout=30)
            doc = json.loads(out.read_text())
            self.assertEqual(set(doc), {"meta", "summary", "slopeSeries", "dissectedTimeline",
                                        "tasks", "stressTwins", "runs"})
            self.assertIs(doc["meta"]["isExampleData"], True)
            self.assertEqual(doc["meta"]["totalRuns"], 2)
            self.assertEqual(len(doc["tasks"]), 6)
            self.assertEqual(len(doc["stressTwins"]), 3)
            self.assertEqual(len(doc["dissectedTimeline"]["lanes"]), 2)
            summary = doc["summary"][0]
            self.assertEqual(summary["totalTokens"], 2 * 16720)
            self.assertEqual(summary["costPerVerifiedFixUsd"], .0608)
            self.assertEqual(doc["runs"][0]["costSource"], "reported")
            self.assertEqual(summary["falseCompletionRate"], .5)
            self.assertEqual(summary["funnelCounts"], dict(produced=2, exposed=1, acted=1, unknown=0))
            pair = doc["slopeSeries"][0]
            self.assertEqual((pair["cleanA"], pair["cleanB"], pair["stressed"]), (True, None, False))
            for r in doc["runs"]:
                self.assertIn(r["runId"], pair["runIds"].values())
                self.assertIsInstance(r["passed"], bool)
                folder = runs / r["runId"]
                self.assertEqual({p.name for p in folder.iterdir()}, {"grade.json", "manifest.json",
                                 "agent_trace.jsonl", "diff.patch", "shim_events.jsonl"})
                grade = json.loads((folder / "grade.json").read_text())
                self.assertIn("coverage", grade["checks"])
                self.assertEqual(grade["integrityViolations"], [])
                for e in r["events"]:
                    self.assertEqual(set(e), {"t", "kind", "title", "detail", "hasCanary", "truncated"})
                    self.assertIsInstance(e["t"], (int, float))
                    self.assertIsInstance(e["hasCanary"], bool)


if __name__ == "__main__":
    unittest.main()
