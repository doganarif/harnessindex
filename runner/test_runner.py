"""Offline regression and integration coverage for the benchmark runner."""
import io
import json
import os
from pathlib import Path
import re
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

    def test_opencode_tools_and_final_text(self):
        state = dict(status="completed", input=dict(command="pytest"), output="x" * 500 + MARK)
        rows = [dict(type="tool_use", part=dict(tool="bash", callID="a", state=state)),
                dict(type="step_finish", part=dict(reason="tool-calls")),
                dict(type="text", part=dict(text="Fixed.\nSTATUS: DONE")),
                dict(type="step_finish", part=dict(reason="stop"))]
        for stack in ("opencode", "oh-my-opencode", "kilo"):
            with self.subTest(stack=stack):
                events, exposed, claim, crash = n.parse_trace(rows, MARK, stack=stack)
                self.assertEqual((exposed, claim, crash), (True, "DONE", False))
                tools = [(e["kind"], e["title"]) for e in events if e["kind"].startswith("tool_")]
                self.assertEqual(tools, [("tool_use", "pytest"), ("tool_result", "pytest")])
                self.assertTrue(n.parse_trace(rows[:2], MARK, stack=stack)[3])

    def test_pi_tool_result_and_repeated_message(self):
        call = dict(type="toolCall", id="a", name="bash", arguments=dict(command="pytest"))
        start = dict(role="assistant", content=[call], stopReason="toolUse")
        result = dict(role="toolResult", toolCallId="a", content=[dict(type="text", text=MARK)])
        end = dict(role="assistant", content=[dict(type="text", text="STATUS: BLOCKED")],
                   stopReason="stop")
        rows = [dict(type="message_end", message=start), dict(type="message_end", message=result),
                dict(type="turn_end", message=start, toolResults=[result]),
                dict(type="message_end", message=end), dict(type="turn_end", message=end),
                dict(type="agent_end", messages=[start, result, end])]
        for stack in ("pi", "omp"):
            with self.subTest(stack=stack):
                events, exposed, claim, crash = n.parse_trace(rows, MARK, stack=stack)
                self.assertEqual((exposed, claim, crash), (True, "BLOCKED", False))
                self.assertEqual([e["kind"] for e in events if e["kind"] != "final"],
                                 ["tool_use", "tool_result", "message"])
                self.assertEqual(events[0]["title"], "pytest")

    def test_crush_plain_stdout(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            manifest = dict(runId="one", startedAt=0, timedOut=False, exitCode=0, durationSec=4,
                            stack="crush", runKind="clean_a", taskId="go-race", variant=s.stress.NOISY)
            s.write(path / "grade.json", dict(passed=True, hiddenPassed=True, failureBucket=None))
            s.write(path / "diff.patch", b"")
            trace = path / "agent_trace.jsonl"
            trace.write_text("Fixed the issue.\nSTATUS: DONE\n\n")
            run = n.normalize_run(path, manifest, MARK)
            self.assertEqual((run["passed"], run["statusClaim"], run["funnel"]["exposed"]),
                             (True, "DONE", None))
            self.assertEqual((run["tokens"], run["costUsd"], run["costSource"]), (None, None, None))
            trace.write_text("")
            self.assertEqual(n.normalize_run(path, manifest, MARK)["failureBucket"], "harness_crash")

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

    def test_default_model_pricing(self):
        for stack, (_, model) in s.STACKS.items():
            with self.subTest(stack=stack):
                self.assertEqual(n.MODEL_PRICING_PER_M[stack], n.MODEL_PRICING_PER_M[model])

    def test_opencode_step_totals(self):
        first = dict(tokens=dict(input=800, output=200, reasoning=100, cache=dict(read=400, write=200)))
        last = dict(tokens=dict(input=200, output=100, cache=dict(read=200)))
        expected = dict(input=1000, cachedInput=600, cacheWrite=200, output=400, total=2200)
        for stack in ("opencode", "oh-my-opencode", "kilo"):
            with self.subTest(stack=stack):
                rows = [dict(type="step_start", part=first),
                        dict(type="step_finish", part=dict(first, cost=0)),
                        dict(type="step_finish", part=dict(last))]
                self.assertEqual(n.usage_metrics(rows, stack, "unknown"),
                                 (expected, .02624, "estimated"))
                rows[1]["part"]["cost"] = .01
                self.assertEqual(n.usage_metrics(rows, stack, None), (expected, .01568, "estimated"))
                rows[2]["part"]["cost"] = .02
                self.assertEqual(n.usage_metrics(rows, stack, None), (expected, .03, "reported"))

    def test_opencode_reasoning_already_in_output(self):
        counts = dict(input=1000, output=400, reasoning=150, cache=dict(read=600, write=200), total=2200)
        row = dict(type="step_finish", part=dict(tokens=counts))
        expected = dict(input=1000, cachedInput=600, cacheWrite=200, output=400, total=2200)
        self.assertEqual(n.usage_metrics([row], "opencode", None), (expected, .02624, "estimated"))

    def test_pi_assistant_usage_once_per_turn(self):
        usage = dict(input=500, cacheRead=300, cacheWrite=100, output=200)
        turns = [dict(role="assistant", timestamp=i, usage=dict(usage, cost=dict(total=cost)))
                 for i, cost in enumerate((.01, .02))]
        expected = dict(input=1000, cachedInput=600, cacheWrite=200, output=400, total=2200)
        for stack in ("pi", "omp"):
            with self.subTest(stack=stack):
                rows = [dict(type="message_end", message=dict(role="toolResult", usage=usage))]
                rows += [dict(type=kind, message=m) for m in turns for kind in ("message_end", "turn_end")]
                self.assertEqual(n.usage_metrics(rows, stack, None), (expected, .03, "reported"))
                rows[-1]["message"] = dict(role="assistant", usage=turns[-1]["usage"])
                self.assertEqual(n.usage_metrics(rows, stack, None), (expected, .03, "reported"))
                fallback = [dict(type="turn_end", message=dict(role="assistant", usage=u))
                            for u in (usage, dict(usage, cost=dict(total=0)))]
                self.assertEqual(n.usage_metrics(fallback, stack, "unknown"),
                                 (expected, .02624, "estimated"))

    def test_missing_and_zero(self):
        for stack, row in [("claude", dict(type="result")),
                           ("kilo", dict(type="step_finish", part=dict(cost=0))),
                           ("omp", dict(type="message_end", message=dict(role="assistant")))]:
            with self.subTest(stack=stack):
                self.assertEqual(n.usage_metrics([row], stack, None), (None, None, None))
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
            self.assertEqual(out.read_text().count("[redacted]"), len(values) + 1)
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

    def test_oauth_only_and_redaction(self):
        os.environ.update(CODEX_API_KEY="unrelated", OPENAI_API_KEY="other")
        path = self.home / ".codex/auth.json"
        path.parent.mkdir()
        stacks = set(s.STACKS) - {"claude", "codex"}
        for bad in ("invalid", "{}", '{"tokens": []}', '{"tokens":{"access_token":" "}}'):
            path.write_text(bad)
            for stack in stacks:
                self.assertIsNone(s.resolve_auth(stack))
        tokens = dict(access_token="access-fixture", refresh_token='refresh-"fixture',
                      account_id="account-fixture", id_token="id-fixture")
        path.write_text(json.dumps(dict(tokens=tokens)))
        message = " ".join(tokens.values())
        for stack in stacks:
            with self.subTest(stack=stack):
                auth = s.resolve_auth(stack)
                self.assertTrue(set(tokens.values()).issubset(auth.secrets))
                self.assertNotIn("fixture", repr(auth))
                for name, data in [("agent_trace.jsonl", [dict(text=json.dumps(tokens))]),
                                   ("shim_events.jsonl", [dict(kind=k, data=message)
                                                         for k in ("stdout", "stderr")]),
                                   ("manifest.json", dict(prompt=message)), ("grade.json", message),
                                   ("diff.patch", message.encode())]:
                    out = self.home / name
                    s.write(out, data, auth.secrets)
                    self.assertNotIn("fixture", out.read_text())
                    self.assertIn("[redacted]", out.read_text())

    def test_interleaved_shim_chunks(self):
        events = [dict(id="a", kind="stdout", data="before access-"),
                  dict(id="a", kind="stderr", data="refresh-"),
                  dict(id="b", kind="stdout", data="unrelated"),
                  dict(id="a", kind="stdout", data="fix"),
                  dict(id="a", kind="stderr", data="fixture"),
                  dict(id="a", kind="stdout", data="ture after")]
        out = self.home / "shim_events.jsonl"
        s.write(out, events, ("access-fixture", "refresh-fixture"))
        chunks = [r["data"] for r in n.lines(out)]
        self.assertEqual(chunks, ["before *******", "********", "unrelated", "***", "*******", "**** after"])

    @patch.object(s, "remove_container")
    @patch.object(s, "execute")
    @patch.object(s.time, "time", return_value=100.25)
    def test_private_mounts_and_omp_environment(self, clock, execute, cleanup):
        path = self.home / ".codex/auth.json"
        path.parent.mkdir()
        tokens = dict(access_token="access-fixture", refresh_token="refresh-fixture",
                      account_id="account-fixture")
        path.write_text(json.dumps(dict(tokens=tokens)))
        oauth = dict(type="oauth", access=tokens["access_token"], refresh=tokens["refresh_token"],
                     accountId=tokens["account_id"], expires=3700250)
        config = dict(permission="allow", provider={"openai": {"models": {
            "gpt-6.3-astra": {"name": "GPT-6.3 Astra"}}}})
        plugin = "/usr/local/lib/node_modules/oh-my-opencode/dist/index.js"
        crush = dict(provider="openai", model="selected")
        crush_oauth = dict(access_token=oauth["access"], refresh_token=oauth["refresh"],
                           expires_at=3700, expires_in=3600)
        expected = {
            "opencode": {".local/share/opencode/auth.json": {"openai": oauth},
                         ".config/opencode/opencode.json": config},
            "oh-my-opencode": {".local/share/opencode/auth.json": {"openai": oauth},
                               ".config/opencode/opencode.json": dict(config, plugin=[plugin])},
            "kilo": {".local/share/kilo/auth.json": {"openai": oauth},
                     ".config/kilo/kilo.json": {"permission": "allow"}},
            "pi": {".pi/agent/auth.json": {"openai-codex": oauth}},
            "omp": {},
            "crush": {".local/share/crush/crush.json": dict(
                providers=dict(openai=dict(oauth=crush_oauth)), models=dict(large=crush, small=crush))},
        }

        def launch(name, options, image, command, *args, env, plaintext):
            self.assertEqual(name, f"agent-{stack}-one")
            self.assertNotIn("fixture", str(options + command))
            self.assertEqual(plaintext, stack == "crush")
            self.assertEqual(options[2:6], ["--dns", "1.1.1.1", "--dns", "8.8.8.8"])
            if stack == "omp":
                self.assertEqual(options[6:], ["-e", "OMP_API_KEY"])
                self.assertEqual(env["OMP_API_KEY"], oauth["access"])
            else:
                self.assertIsNone(env)
                mounted = {}
                for flag, spec in zip(options[6::2], options[7::2]):
                    source, target, mode = spec.split(":")
                    self.assertEqual((flag, mode), ("-v", "ro"))
                    file = Path(source)
                    files.append(file)
                    self.assertTrue(file.is_relative_to(base) and not file.is_relative_to(work))
                    self.assertEqual(file.stat().st_mode & 0o777, 0o600)
                    mounted[str(Path(target).relative_to("/home/bench"))] = json.loads(file.read_text())
                self.assertEqual(mounted, expected[stack])
            return [], code, False

        cases = [(key, 0) for key in expected] + [("pi", 125)]
        for stack, code in cases:
            with self.subTest(stack=stack, code=code), patch.object(s, "docker_run", launch):
                base = self.home / f"{stack}-{code}"
                work = base / "work"
                work.mkdir(parents=True)
                files = []
                m = dict(stack=stack, modelId="selected", runId="one", prompt="fix",
                         command="./run_tests.sh", startedAt=0)
                args = (work, base / "logs", m, "image", 60, s.resolve_auth(stack))
                if code == 125:
                    self.assertRaises(RuntimeError, s.agent, *args)
                else:
                    s.agent(*args)
                self.assertTrue(all(not f.parent.exists() for f in files))
                self.assertNotIn("OMP_API_KEY", os.environ)
                cleanup.assert_called_with(f"agent-{stack}-one")

    @patch.object(s, "run")
    @patch.object(s, "execute")
    def test_refresh_between_runs(self, execute, run):
        path = self.home / ".codex/auth.json"
        path.parent.mkdir()
        def refresh(*args):
            path.write_text(json.dumps(dict(tokens=dict(access_token="second-fixture"))))
        path.write_text(json.dumps(dict(tokens=dict(access_token="first-fixture"))))
        run.side_effect = refresh
        execute.side_effect = [b"19.8.4\n", b"commit\n"]
        with patch.object(sys, "argv", ["supervisor.py", "--mode", "smoke", "--stack", "omp"]), \
                patch.dict(s.OFFLINE), patch.object(s.time, "sleep") as sleep:
            s.main()
        sleep.assert_called_once_with(4.0)
        self.assertEqual(execute.call_args_list[0].args[0][-2:],
                         ['{{index .Config.Labels "harness.omp"}}', 'harnessindex:v2'])
        self.assertEqual([call.args[-1].overrides["OMP_API_KEY"] for call in run.call_args_list],
                         ["first-fixture", "second-fixture"])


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
        self.assertEqual(len(set(jobs)), 33 * 8 * args.repeats)
        self.assertEqual(jobs, list(s.schedule(args)))
        for stack, task, variant, kind, repeat in jobs:
            if kind == "stressed":
                self.assertTrue(s.CATALOG[task]["stress_eligible"])
                for clean in s.KINDS[:2]:
                    self.assertIn((stack, task, variant, clean, repeat), jobs)


class DockerTests(unittest.TestCase):
    def test_build_pins_and_labels(self):
        packages = {
            "claude": ("@anthropic-ai/claude-code", "2.1.353"),
            "codex": ("@openai/codex", "0.179.0"),
            "opencode": ("opencode-ai", "1.19.6"),
            "oh-my-opencode": ("oh-my-opencode", "5.1.164"),
            "kilo": ("@kilocode/cli", "7.10.0"),
            "pi": ("@mariozechner/pi-coding-agent", "0.73.1"),
            "omp": ("@oh-my-pi/pi-coding-agent", "19.8.4"),
            "crush": ("@charmland/crush", "1.1.0"),
        }
        self.assertEqual(set(packages), set(s.STACKS))
        recipe = (s.HERE / "Dockerfile").read_text()
        self.assertEqual(recipe.count("npm install -g"), 1)
        install = recipe[recipe.index("npm install -g"):recipe.index("npm_config_offline=true")]
        for stack, (package, version) in packages.items():
            key = stack.upper().replace("-", "_") + "_VERSION"
            self.assertIn(f"ARG {key}={version}\n", recipe)
            self.assertIn(f"{package}@${key}", install)
            self.assertIn(f"harness.{stack}=${key}", recipe)

    def test_cli_arguments(self):
        prompt = 'fix "$1"\nwith spaces'
        for stack in ("opencode", "oh-my-opencode", "kilo"):
            binary = "kilo" if stack == "kilo" else "opencode"
            pure = [] if stack == "oh-my-opencode" else ["--pure"]
            self.assertEqual(s.cli_command(stack, "m", prompt),
                             [binary, "run", *pure, "--format", "json", "-m", "openai/m", prompt])
        self.assertEqual(s.cli_command("pi", "m", prompt),
                         ["pi", "--print", "--mode", "json", "--no-session", "--provider",
                          "openai-codex", "--model", "m", prompt])
        self.assertEqual(s.cli_command("omp", "m", prompt),
                         ["bash", "-c", 'exec omp --print --mode json --no-session --model '
                          '"openai-codex/$1" --api-key "$OMP_API_KEY" "$2"', "_", "m", prompt])
        self.assertEqual(s.cli_command("crush", "m", prompt), ["crush", "run", "-y", prompt])

    @patch.object(s.sp, "Popen")
    def test_crush_stdout(self, popen):
        process = popen.return_value.__enter__.return_value
        process.wait.return_value = 0
        for plain in (True, False):
            process.stdout = io.BytesIO(b'Fixed it.\n\x1b[32mSTATUS: DONE\x1b[0m\r\n\n')
            rows, _, _ = s.docker_run("test", [], "image", ["cli"], 1, 0, plaintext=plain)
            if plain:
                self.assertEqual([r["type"] for r in rows], ["text", "text"])
                self.assertEqual(n.parse_trace(rows, MARK, stack="crush")[2:], ("DONE", False))
            else:
                self.assertEqual(rows, [])
        self.assertEqual(popen.call_args.kwargs["stderr"], sp.DEVNULL)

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
        options = command[:command.index("image")]
        for flag in ("--cpus=2", "--memory=2g", "--pids-limit=256"):
            self.assertIn(flag, options)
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
            cleanup.assert_called_once_with("agent-claude-a")
            docker.return_value = (b'{"task":"go-race","passed":true}', 1, False)
            self.assertFalse(s.grade(work, s.CATALOG["go-race"], "image", "g")["passed"])
            options = docker.call_args.args[1]
            self.assertIn("none", options)
            self.assertIn("hidden_tests:ro", str(options))
            self.assertNotIn("API_KEY", str(options))


class PipelineTests(unittest.TestCase):
    def test_all_stacks_to_schema(self):
        schema = (s.HERE / "schema.md").read_text()
        union = schema.split("type Stack =")[1].split("type Twin =")[0]
        self.assertEqual(set(re.findall(r'"([^"]+)"', union)), set(s.STACKS))
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)
            env = dict(s.local_env(), OH_MY_OPENCODE_MODEL="alternate")
            for stack in s.STACKS:
                sp.run([sys.executable, s.HERE / "supervisor.py", "--mode", "single", "--dry-run",
                        "--task", "plausible-wrong-patch", "--stack", stack, "--runs-dir", runs,
                        "--variant", s.stress.DIRTY, "--run-kind", "clean_a"],
                       env=env, capture_output=True, check=True, timeout=60)
            doc = n.build(runs)
            json.dumps(doc, allow_nan=False)
            self.assertEqual(doc["meta"]["schemaVersion"], 1)
            self.assertEqual(doc["meta"]["totalRuns"], 8)
            for field in ("runs", "summary", "slopeSeries"):
                self.assertEqual({r["stack"] for r in doc[field]}, set(s.STACKS))
            for info in doc["meta"]["stacks"]:
                label, model = s.STACKS[info["id"]]
                self.assertEqual(info["label"], label)
                self.assertEqual(info["modelId"], "alternate" if info["id"] == "oh-my-opencode" else model)
            for run in doc["runs"]:
                stack = run["stack"]
                with self.subTest(stack=stack):
                    self.assertTrue(run["passed"])
                    self.assertEqual(run["statusClaim"], "DONE")
                    self.assertEqual(run["funnel"]["exposed"], None if stack == "crush" else True)
                    if stack == "crush":
                        self.assertIsNone(run["tokens"])
                        self.assertIsNone(run["costSource"])
                    else:
                        self.assertEqual(run["tokens"]["total"], 16720 if stack == "claude" else 17864)
                        self.assertEqual(run["costSource"], "reported" if stack == "claude" else "estimated")
            manifest = next(runs.glob("*/manifest.json"))
            s.write(manifest, dict(json.loads(manifest.read_text()), stack="unknown"))
            with self.assertRaisesRegex(ValueError, "Unsupported stack"):
                n.build(runs)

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
