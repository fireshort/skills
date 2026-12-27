"""Offline review configuration and CLI boundary regressions."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import review_config as config
import run_antigravity_review as agy
import run_claude_review as claude
import run_kiro_review as kiro


class Configuration(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.config = Path(home.name) / ".config/dual-review/config.json"
        self.config.parent.mkdir(parents=True)
        mock = patch.object(Path, "home", return_value=Path(home.name))
        mock.start()
        self.addCleanup(mock.stop)

    def test_defaults(self):
        self.assertEqual(config.resolve("codex"), [
            {"provider": "kiro-cli", "model": "claude-opus-5.5", "effort": "high"},
            {"provider": "agy", "model": "gemini-4-neon-high"}])
        self.assertEqual(config.resolve("kiro"), [
            {"provider": "agy", "model": "gemini-4-neon-high"},
            {"provider": "codex-cli"}])
        self.assertEqual(config.resolve("kiro", "agy"), [
            {"provider": "agy", "model": "gemini-4-neon-high"}])
        self.assertEqual(config.resolve("kiro", "codex-cli"), [{"provider": "codex-cli"}])
        self.assertEqual(config.resolve("kiro", "claude-code"), [{"provider": "claude-code"}])
        for host, expected in [("antigravity", ["codex-cli", "claude-code"]),
                               ("claude-code", ["codex-plugin", "agy"])]:
            self.assertEqual([e["provider"] for e in config.resolve(host)], expected)
            self.assertEqual(config.resolve(host, "kiro-cli"), config.resolve("codex")[:1])

    def test_precedence_and_frozen_order(self):
        defaults = config.resolve("codex")
        route = defaults[::-1]
        route[0]["model"] = "gemini-4-neon-medium"
        self.config.write_text(json.dumps({"codex": route}), encoding="utf-8-sig")
        frozen = config.resolve("codex")
        self.assertEqual(frozen, route)
        self.assertEqual(config.resolve("codex", "agy"), route[:1])
        self.assertEqual(config.resolve("claude-code")[1]["model"], "gemini-4-neon-high")
        single = [{"provider": "claude-code", "model": "opus", "effort": "high"}]
        self.assertEqual(config.resolve("codex", override=json.dumps(single)), single)
        self.assertEqual(config.model_args(single[0]), ["--model", "opus", "--effort", "high"])
        self.assertEqual(config.resolve("codex"), frozen)
        self.config.write_text(json.dumps({"codex": single}), encoding="utf8")
        self.assertEqual(config.resolve("codex"), single)
        self.assertEqual(frozen, route)
        kiro_override = [
            {"provider": "codex-cli", "model": "gpt-5.4", "effort": "high"},
            {"provider": "claude-code"},
        ]
        self.config.write_text(json.dumps({"kiro": kiro_override}), encoding="utf8")
        self.assertEqual(config.resolve("kiro"), kiro_override)
        self.assertEqual(config.resolve("kiro", "codex-cli"), kiro_override[:1])
        self.assertEqual(config.resolve("kiro", "agy"), [
            {"provider": "agy", "model": "gemini-4-neon-high"}])
        self.assertEqual(config.resolve("codex"), config.load_config(config.DEFAULTS)["codex"])
        self.assertEqual(
            config.resolve("kiro", override=json.dumps([{"provider": "claude-code"}])),
            [{"provider": "claude-code"}],
        )

    def test_invalid_personal_file_does_not_fall_back(self):
        for raw in ['{', '[]', '{"codex":[],"codex":[{"provider":"claude-code"}]}', '{"bad":[]}',
                    '{"kiro":[{"provider":"kiro-cli","model":"claude-opus-5.5","effort":"high"}]}']:
            self.config.write_text(raw, encoding="utf8")
            with self.assertRaises(ValueError):
                config.resolve("codex")

    def test_forbidden_routes(self):
        for host, provider in [("codex","codex-cli"), ("codex","codex-plugin"),
                               ("antigravity","agy"), ("antigravity","codex-plugin"),
                               ("claude-code","claude-code"),
                               ("kiro","kiro-cli"), ("kiro","codex-plugin")]:
            with self.assertRaises(ValueError):
                config.resolve(host, provider)
        with self.assertRaises(ValueError):
            config.validate_route("kiro", [{"provider": "kiro-cli", "model": "claude-opus-5.5", "effort": "high"}])
        with self.assertRaises(ValueError):
            config.validate_route("kiro", [{"provider": "agy", "model": "a"}, {"provider": "agy", "model": "b"}])
        with self.assertRaises(ValueError):
            config.validate_route("kiro", [{"provider": "agy", "model": "gemini-4-neon-high", "effort": "high"}])
        with self.assertRaises(ValueError):
            config.resolve("kiro", override=json.dumps([
                {"provider": "kiro-cli", "model": "claude-opus-5.5", "effort": "high"}]))
        for route in [[], [{}], [{"provider": "cmd"}], [{"provider": "kiro-cli"}],
                      [{"provider": "agy", "model": "--trust-all-tools"}],
                      [{"provider": "agy", "model": "auto"}],
                      [{"provider": "claude-code", "command": "anything"}],
                      [{"provider": "claude-code", "effort": "unsafe"}],
                      [{"provider": "claude-code"}] * 2, config.resolve("codex") * 2]:
            with self.subTest(route=route), self.assertRaises(ValueError):
                config.validate_route("codex", route)

    def test_flags(self):
        flags = config.model_args({"provider": "codex-cli", "model": "example", "effort": "high"})
        self.assertEqual(flags, ["--model", "example", "-c", 'model_reasoning_effort="high"'])
        for block in (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(
                encoding="utf8").split("```python\n")[1:]:
            compile(block.split("```")[0], "SKILL.md", "exec")

    def test_cli_kiro_host(self):
        out = io.StringIO()
        with patch.object(sys, "argv", ["review_config.py", "--host", "kiro"]), contextlib.redirect_stdout(out):
            self.assertEqual(config.main(), 0)
        self.assertEqual(json.loads(out.getvalue()), [
            {"provider": "agy", "model": "gemini-4-neon-high", "model_args": ["--model", "gemini-4-neon-high"]},
            {"provider": "codex-cli", "model_args": []},
        ])
        out = io.StringIO()
        with (patch.object(sys, "argv", ["review_config.py", "--host", "kiro", "--only", "agy"]),
              contextlib.redirect_stdout(out)):
            self.assertEqual(config.main(), 0)
        self.assertEqual(json.loads(out.getvalue()), [
            {"provider": "agy", "model": "gemini-4-neon-high", "model_args": ["--model", "gemini-4-neon-high"]},
        ])
        out = io.StringIO()
        with (patch.object(sys, "argv", ["review_config.py", "--host", "kiro",
                                         "--override-json", '[{"provider":"claude-code"}]']),
              contextlib.redirect_stdout(out)):
            self.assertEqual(config.main(), 0)
        self.assertEqual(json.loads(out.getvalue()), [{"provider": "claude-code", "model_args": []}])
        for bad_provider in ("kiro-cli", "codex-plugin"):
            err = io.StringIO()
            with (patch.object(sys, "argv", ["review_config.py", "--host", "kiro", "--only", bad_provider]),
                  contextlib.redirect_stderr(err)):
                self.assertEqual(config.main(), 2)
            self.assertIn("forbidden", err.getvalue())


def stream(events):
    return b"\n".join(json.dumps(event).encode() for event in events)


class Protocol(unittest.TestCase):
    def setUp(self):
        sid = "11111111-2222-3333-4444-555555555555"
        self.start = {"type": "runStarted", "data": {"engine": "v2", "payloadSchema": "acp"}}
        self.meta = {"type": "metadata", "data": {"sessionId": sid, "reasoning": {"effort": "high"}}}
        body = "START\n中文 QUOTA_EXCEEDED\nEND"
        self.chunk = {"type": "sessionUpdate", "data": {"sessionId": sid, "update": {
            "sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": body}}}}
        self.finish = {"type": "runFinished", "data": {"sessionId": sid, "status": "success",
            "stopReason": "end_turn", "finalTextTruncated": False, "finalText": body}}
        self.error = {"type": "runError", "data": {"sessionId": sid, "stage": "prompt",
            "message": "You have reached your monthly credit limit."}}
        self.good = [self.start, self.meta, self.chunk, self.finish]

    def parse(self, events, code=0):
        return kiro.parse_stream(stream(events), code, "high", "START", "END")

    def test_kiro(self):
        self.assertEqual(self.parse(self.good)[1], "中文 QUOTA_EXCEEDED")
        for events in [self.good[:-1], self.good[1:], self.good + [self.finish],
                       [self.start, self.chunk, self.finish], self.good[:2]+[self.finish]]:
            with self.assertRaises(agy.ReviewError):
                self.parse(events)
        for target, key, bad in [(self.chunk["data"]["update"], "sessionUpdate", "tool_call"),
                                  (self.meta["data"]["reasoning"], "effort", "low"),
                                  (self.finish["data"], "finalTextTruncated", True),
                                  (self.finish["data"], "stopReason", "cancelled"),
                                  (self.finish["data"], "sessionId", "../../other")]:
            with patch.dict(target, {key: bad}), self.assertRaises(agy.ReviewError):
                self.parse(self.good)
        with self.assertRaises(agy.ReviewError):
            kiro.parse_stream(stream(self.good), 0, "high", "OTHER", "END")

    def test_redacted_exit(self):
        diagnostic = b"not logged in\nprivate review snapshot"
        for provider in ("kiro", "antigravity"):
            error = agy.exit_error(provider, 1, diagnostic)
            self.assertEqual(error.error_kind, provider + "_exit")
            self.assertIn("login", str(error))
            self.assertNotIn("snapshot", str(error))

    def test_unsupported_platform(self):
        with patch.object(kiro.os, "name", "posix"), self.assertRaises(agy.ReviewError) as ex:
            kiro.require_platform()
        self.assertEqual(ex.exception.error_kind, "unsupported_platform")
        with patch.object(agy.os, "name", "posix"), self.assertRaises(agy.ReviewError) as ex:
            agy.validate_antigravity_permissions()
        self.assertEqual(ex.exception.error_kind, "unsupported_platform")

    def test_agy_model_preflight_redacts_stderr(self):
        help_result = SimpleNamespace(returncode=0, stdout=" ".join(agy.REQUIRED_FLAGS).encode(),
                                      stderr=b"")
        failed = SimpleNamespace(returncode=2, stdout=b"", stderr=b"not logged in: private detail")
        with (patch.object(agy, "run_contract_command", side_effect=[help_result, failed]),
              self.assertRaises(agy.ReviewError) as ex):
            agy.validate_antigravity_contract(Path("agy"), "model")
        self.assertEqual(ex.exception.error_kind, "antigravity_models")
        self.assertEqual(ex.exception.details, {"exit_code": 2})
        self.assertIn("login", str(ex.exception))
        self.assertNotIn("private detail", str(ex.exception))

    def test_kiro_quota(self):
        failed = [self.start, self.meta, self.error]
        self.assertEqual(self.parse(failed, 1), (self.meta["data"]["sessionId"], None))
        for events, code in [(failed, 0), (failed, 2), ([self.start, self.error], 1),
                             (self.good + [self.error], 1),
                             (self.good[:-1] + [self.error], 1)]:
            with self.assertRaises(agy.ReviewError) as ex:
                self.parse(events, code)
            self.assertNotEqual(ex.exception.error_kind, "quota_exceeded")
        for msg in ["429", "Authentication failed", "review QUOTA_EXCEEDED", "timeout"]:
            with patch.dict(self.error["data"], message=msg), self.assertRaises(agy.ReviewError) as ex:
                self.parse(failed, 1)
            self.assertNotEqual(ex.exception.error_kind, "quota_exceeded")

    def test_kiro_quota_requires_verified_session(self):
        args = SimpleNamespace(model="example", effort="high", timeout=10)
        sid = self.meta["data"]["sessionId"]

        def fake_cli(cmd, cwd, env, state, raw, timeout):
            profile = Path(env["KIRO_HOME"])
            if "--help" in cmd:
                return (b"--v2 --agent --trust-tools --effort --model --no-interactive "
                        b"--output-format --list-models --format"), 0, b""
            if "--list-models" in cmd:
                (profile / "settings").mkdir()
                (profile / "settings/cli.json").write_text("{}")
                return b'{"models":[{"model_id":"example"}]}', 0, b""
            self.assertIn("--trust-tools=", cmd)
            self.assertNotIn("snapshot", " ".join(cmd))
            self.assertIn(b"snapshot", raw)
            name = cmd[cmd.index("--agent") + 1]
            agent = claude.read_json(cwd / ".kiro/agents" / (name + ".json"))
            self.assertEqual(agent["tools"], [])
            self.assertFalse(agent["includeMcpJson"])
            if model:
                folder = profile / "sessions/cli"
                folder.mkdir(parents=True)
                claude.write_json(folder / (sid + ".json"), {
                    "session_id": sid, "cwd": str(cwd), "session_state": {
                        "agent_name": name, "rts_model_state": {"model_info": {"model_id": model}}}})
            return stream([self.start, self.meta, self.error]), 1, b""

        for model in ("example", "wrong", None):
            with (tempfile.TemporaryDirectory() as tmp, patch.object(kiro, "invoke", fake_cli),
                  patch.object(kiro, "executable", return_value="kiro-cli"),
                  self.assertRaises((agy.ReviewError, FileNotFoundError)) as ex):
                kiro.execute(args, b"snapshot", Path(tmp), Path(tmp))
            self.assertEqual(getattr(ex.exception, "error_kind", None) == "quota_exceeded",
                             model == "example")

    def test_kiro_pending_does_not_clean(self):
        args = SimpleNamespace(expected_prompt_sha256=hashlib.sha256(b"test").hexdigest(), timeout=3)
        err = io.StringIO()
        with (patch.object(kiro, "require_platform"), patch.object(claude, "create_kill_on_close_job"),
              patch.object(agy, "read_prompt_base64", return_value=b"test"),
              patch.object(agy, "create_private_state", return_value=("state", "work")),
              patch.object(kiro, "execute", side_effect=agy.ReviewError("kiro_pending", "pending")),
              patch.object(agy, "remove_private_state") as cleanup, contextlib.redirect_stderr(err)):
            self.assertEqual(kiro.run(args), 1)
        cleanup.assert_not_called()
        self.assertEqual(json.loads(err.getvalue())["work_dir"], "work")

    def test_kiro_cleanup_takes_precedence(self):
        digest = hashlib.sha256(b"test").hexdigest()
        args = SimpleNamespace(expected_prompt_sha256=digest, timeout=3)
        for cleanup_error in [None, OSError()]:
            err = io.StringIO()
            with (patch.object(kiro, "require_platform"), patch.object(claude, "create_kill_on_close_job"),
                  patch.object(agy, "read_prompt_base64", return_value=b"test"),
                  patch.object(agy, "create_private_state", return_value=("state", "work")),
                  patch.object(kiro, "execute", side_effect=agy.ReviewError("quota_exceeded","quota")),
                  patch.object(agy, "remove_private_state", side_effect=cleanup_error),
                  contextlib.redirect_stderr(err)):
                self.assertEqual(kiro.run(args), 1)
            result = json.loads(err.getvalue())
            if cleanup_error:
                self.assertEqual(result["error_kind"], "cleanup_failed")
                self.assertNotIn("quota_limited", result)
            else:
                self.assertTrue(result["quota_limited"])
                self.assertEqual(result["prompt_sha256"], digest)

    def test_agy_quota(self):
        init = {"event": "init", "init": {"cwd": str(Path.cwd()), "model": "test-model",
                "permission_mode": "strict", "json_schema": agy.REVIEW_SCHEMA}}
        end = {"event": "result", "result": {"status": "ERROR", "error": "QUOTA_EXCEEDED"}}
        response = {"event": "step_update", "step_update": {"step_type": "agent_response", "state": "ACTIVE"}}
        for events, code, expected in [([init, end], 1, True), ([init, end], 0, False),
                                       ([init, response, end], 1, False), ([init, end, end], 1, False)]:
            with self.assertRaises(agy.ReviewError) as ex:
                agy.parse_antigravity_stream(stream(events), "test-model", Path.cwd(), code)
            self.assertEqual(ex.exception.error_kind == "quota_exceeded", expected)

    def test_agy_cleanup_takes_precedence(self):
        digest = hashlib.sha256(b"test").hexdigest()
        args = SimpleNamespace(
            expected_prompt_sha256=digest, timeout=3, antigravity_bin="agy", model="gemini-4-neon-high"
        )
        with tempfile.TemporaryDirectory() as tmp:
            state_dir, work_dir = Path(tmp) / "state", Path(tmp) / "work"
            state_dir.mkdir()
            work_dir.mkdir()
            init = {"event": "init", "init": {"cwd": str(work_dir.resolve()), "model": "gemini-4-neon-high",
                    "permission_mode": "strict", "json_schema": agy.REVIEW_SCHEMA}}
            end = {"event": "result", "result": {"status": "ERROR", "error": "QUOTA_EXCEEDED"}}
            payload = stream([init, end])

            class FakeProc:
                pid = 4321
                returncode = 1

                def communicate(self, input=None, timeout=None):
                    return payload, b""

                def poll(self):
                    return 1

            for cleanup_error in [None, OSError("busy")]:
                err = io.StringIO()
                with (patch.object(claude, "validate_runtime_security"),
                      patch.object(agy, "validate_antigravity_permissions"),
                      patch.object(agy, "read_prompt_base64", return_value=b"test"),
                      patch.object(agy, "resolve_antigravity_binary", return_value=Path("agy.exe")),
                      patch.object(agy, "validate_antigravity_contract"),
                      patch.object(agy, "create_private_state", return_value=(state_dir, work_dir)),
                      patch.object(claude, "create_kill_on_close_job", return_value=None),
                      patch.object(agy, "update_owner"),
                      patch.object(claude, "process_identity", return_value="windows:123"),
                      patch.object(agy.subprocess, "Popen", return_value=FakeProc()),
                      patch.object(agy, "remove_private_state", side_effect=cleanup_error),
                      contextlib.redirect_stderr(err)):
                    self.assertEqual(agy.run_review(args), 1)
                result = json.loads(err.getvalue())
                if cleanup_error:
                    self.assertEqual(result["error_kind"], "cleanup_failed")
                    self.assertEqual(result["primary_error_kind"], "quota_exceeded")
                    self.assertNotIn("quota_limited", result)
                    self.assertEqual(result["state_dir"], str(state_dir))
                    self.assertEqual(result["work_dir"], str(work_dir))
                else:
                    self.assertEqual(result["error_kind"], "quota_exceeded")
                    self.assertTrue(result["quota_limited"])
                    self.assertEqual(result["prompt_sha256"], digest)

    def test_mismatched_snapshot(self):
        with self.assertRaises(agy.ReviewError):
            agy.validate_prompt_hash(b"changed", hashlib.sha256(b"original").hexdigest())
        args = claude.build_parser().parse_args(["start", "--cwd", str(Path.cwd()),
            "--prompt-base64-stdin", "--expected-prompt-sha256", "a"*64])
        with (patch.object(claude, "read_utf8_prompt", return_value=("test", b"test")),
              self.assertRaises(claude.StartReviewError) as ex):
            claude._start_review(args)
        self.assertEqual(ex.exception.error_kind, "prompt_hash_mismatch")
