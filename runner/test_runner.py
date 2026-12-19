"""Offline regression and integration coverage for the benchmark runner."""
import io
import json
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
            s.agent(work, Path(tmp) / "logs", m, "image", 60)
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
