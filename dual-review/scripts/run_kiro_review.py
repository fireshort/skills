"""Run one tool-free Kiro V2 review. Only the approved snapshot goes to stdin."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys

import review_config
import run_antigravity_review as shared
from run_antigravity_review import ReviewError
import run_claude_review as lifecycle


def require_platform() -> None:
    if os.name != "nt":
        raise ReviewError("unsupported_platform", "Kiro requires Windows Job Object supervision")


def executable() -> Path:
    name = "kiro-cli.exe"
    # Do not resolve a program from the repository or a relative PATH entry.
    found = next((str(Path(p) / name) for p in os.get_exec_path()
                  if Path(p).is_absolute() and shutil.which(str(Path(p) / name))), None)
    if Path(os.environ.get("LOCALAPPDATA", "")).is_absolute() and not found:
        found = str(Path(os.environ["LOCALAPPDATA"]) / "Kiro-Cli" / name)
    if not found or not Path(found).is_file():
        raise ReviewError("kiro_missing", "install kiro-cli or restore PATH")
    path = Path(found).resolve()
    if path.suffix.lower() != ".exe":
        raise ReviewError("kiro_launcher", "native kiro-cli.exe required")
    return path


def quota_message(message: str) -> bool:
    # V2 emits a prompt-stage runError message, not a typed V3 error.
    prefix = "Internal error (code -32603): Encountered an error in the response stream: "
    return message.removeprefix(prefix).strip() in {
        "QUOTA_EXCEEDED", "QUOTA_EXHAUSTED", "Monthly credit limit exceeded",
        "You have reached your monthly credit limit.",
        "You have reached your monthly usage limit.",
        "You've reached your monthly usage limit. Please return next month to continue building.",
        "You have exhausted your monthly credits.",
    }


def parse_stream(raw: bytes, code: int, effort: str, first: str, last: str) -> tuple[str, str | None]:
    """None denotes a possible quota failure, pending private session verification."""
    events = [review_config.parse(line) for line in raw.decode("utf-8").split("\n") if line.strip()]
    if len(events) < 2 or events[0].get("type") != "runStarted":
        raise ReviewError("kiro_protocol", "expected runStarted")
    header = events[0]["data"]
    if header.get("engine") != "v2" or header.get("payloadSchema") != "acp":
        raise ReviewError("kiro_protocol", "unexpected Kiro engine or schema")
    session = None
    confirmed = False
    chunks = []
    for index, event in enumerate(events[1:], 1):
        kind, data = event["type"], event["data"]
        sid = data["sessionId"]
        if not isinstance(sid, str) or not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", sid):
            raise ReviewError("kiro_protocol", "invalid session ID")
        if session and sid != session:
            raise ReviewError("kiro_protocol", "session changed")
        session = sid
        if index == len(events) - 1:
            break
        if kind == "metadata":
            actual = data.get("reasoning", {}).get("effort")
            if actual is not None:
                if actual != effort:
                    raise ReviewError("kiro_effort", "unexpected reasoning effort")
                confirmed = True
        elif kind == "sessionUpdate":
            update = data["update"]
            if update["sessionUpdate"] not in ("agent_message_chunk", "agent_thought_chunk"):
                raise ReviewError("kiro_tool_use", "tool call or unsupported session update")
            if update["content"]["type"] != "text":
                raise ReviewError("kiro_protocol", "unexpected content")
            if update["sessionUpdate"] == "agent_message_chunk":
                chunks.append(update["content"]["text"])
        else:
            raise ReviewError("kiro_protocol", "unexpected event or premature terminal")
    if code != 0:
        if (code == 1 and confirmed and kind == "runError" and data.get("stage") == "prompt"
                and not data.keys() - {"sessionId", "stage", "message"}
                and not chunks and quota_message(data.get("message", ""))):
            return session, None
        raise ReviewError("kiro_exit", f"Kiro failed with exit {code}")
    if (kind != "runFinished" or data.get("status") != "success"
            or data.get("stopReason") != "end_turn" or data.get("finalTextTruncated") is not False
            or not confirmed or not chunks or "".join(chunks) != data.get("finalText")):
        raise ReviewError("kiro_protocol", "incomplete review or unconfirmed effort")
    lines = data["finalText"].strip().splitlines()
    body = "\n".join(lines[1:-1]).strip()
    if (not body or not lifecycle.receipt_line_matches(lines[0], first, (lifecycle.START_RECEIPT_LABEL,))
            or not lifecycle.receipt_line_matches(lines[-1], last, (lifecycle.END_RECEIPT_LABEL,))):
        raise ReviewError("receipt_missing", "missing receipts or empty review")
    return session, body


def invoke(command, cwd, env, state, raw, timeout):
    flags = subprocess.CREATE_NO_WINDOW | lifecycle.WINDOWS_CREATE_SUSPENDED
    shared.update_owner(state, phase="spawning_child", atomic_job=True)
    proc = subprocess.Popen(command, cwd=cwd, env=env,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=flags)
    job = None
    try:
        shared.update_owner(state, phase="running", agy_pid=proc.pid, agy_identity=None)
        identity = lifecycle.process_identity(proc.pid)
        if identity is None:
            raise ReviewError("kiro_process", "cannot verify Kiro process")
        shared.update_owner(state, agy_identity=identity)
        job = lifecycle.create_kill_on_close_job(proc.pid)
        lifecycle.resume_suspended_process(proc.pid)
        out, err = proc.communicate(input=raw, timeout=timeout)
        if any(line.lower().startswith(b"[warn] failed to set effort ") for line in err.splitlines()):
            raise ReviewError("kiro_effort", "Kiro rejected the requested effort")
        if proc.returncode and (not out.strip() or not raw):
            raise shared.exit_error("kiro", proc.returncode, err)
        return out, proc.returncode, err[-4096:]
    finally:
        lifecycle.close_job(job)
        if proc.poll() is None and lifecycle.terminate_popen(proc):
            raise ReviewError("kiro_pending", "cannot establish Kiro process tree exit")


def execute(args, raw: bytes, state: Path, work: Path) -> str:
    home, cwd = work / "profile", work / "workspace"
    home.mkdir()
    cwd.mkdir()
    env = dict(os.environ, KIRO_HOME=str(home), KIRO_CLI_HOME=str(home))
    cli = [str(executable()), "chat", "--v2"]
    help_text, code, _ = invoke([*cli, "--help"], cwd, env, state, b"", 30)
    required = {"--v2", "--agent", "--trust-tools", "--effort", "--model",
                "--no-interactive", "--output-format", "--list-models", "--format"}
    if code or not required.issubset(help_text.decode("utf-8").split()):
        raise ReviewError("kiro_contract", "Kiro chat flags incompatible")
    models, code, _ = invoke([*cli, "--list-models", "--format", "json"], cwd, env, state, b"", 90)
    if code or not (home / "settings/cli.json").is_file():
        raise ReviewError("kiro_preflight", "check Kiro login and private profile support")
    try:
        available = review_config.parse(models.decode("utf-8"))["models"]
        ids = {m["model_id"] for m in available}
    except (ValueError, KeyError, TypeError) as exc:
        raise ReviewError("kiro_preflight", "invalid Kiro model catalog") from exc
    if args.model not in ids:
        raise ReviewError("kiro_model_unavailable", "requested Kiro model not listed")

    name = "dual-review-" + secrets.token_hex(12)
    agents = cwd / ".kiro/agents"
    agents.mkdir(parents=True)
    lifecycle.write_json(agents / (name + ".json"), {
        "name": name, "tools": [], "resources": [], "hooks": {},
        "includeMcpJson": False, "mcpServers": {}, "prompt": lifecycle.SYSTEM_GUARD,
    })
    first = lifecycle.START_RECEIPT_PREFIX + secrets.token_hex(16)
    last = lifecycle.END_RECEIPT_PREFIX + secrets.token_hex(16)
    command = [*cli, "--agent", name, "--model", args.model, "--effort", args.effort,
               "--no-interactive", "--trust-tools=", "--output-format", "stream-json"]
    framed = lifecycle.frame_review_prompt(raw, first, last)
    output, code, stderr = invoke(command, cwd, env, state, framed, args.timeout)
    try:
        sid, review = parse_stream(output, code, args.effort, first, last)
    except (ValueError, TypeError, KeyError, AttributeError, ReviewError) as exc:
        if code:
            raise shared.exit_error("kiro", code, stderr) from exc
        raise
    try:
        record = lifecycle.read_json(home / "sessions/cli" / (sid + ".json"))
    except (ValueError, OSError) as exc:
        raise ReviewError("kiro_session", "private session missing or malformed") from exc
    session = record["session_state"]
    if (record["session_id"] != sid or Path(record["cwd"]).resolve() != cwd.resolve()
            or session["agent_name"] != name
            or session["rts_model_state"]["model_info"]["model_id"] != args.model):
        raise ReviewError("kiro_session", "session, workspace, agent or model mismatch")
    if review is None:
        raise ReviewError("quota_exceeded", "Kiro reported exhausted quota")
    return review


def run(args) -> int:
    try:
        lifecycle.validate_runtime_security()
        require_platform()
        if args.timeout < 1:
            raise ReviewError("invalid_timeout", "timeout must be positive")
        raw = shared.read_prompt_base64()
        shared.validate_prompt_hash(raw, args.expected_prompt_sha256)
        # Share the existing paired ownership protocol and orphan sweep. The agy_pid
        # field in that on-disk protocol records the synchronous CLI child.
        lifecycle.create_kill_on_close_job(os.getpid())
        state, work = shared.create_private_state()
        try:
            review = execute(args, raw, state, work)
        finally:
            primary = sys.exc_info()[1]
            if isinstance(primary, ReviewError) and primary.error_kind == "kiro_pending":
                primary.details.update(state_dir=str(state), work_dir=str(work))
                raise primary
            try:
                shared.remove_private_state(state, work)
            except Exception as exc:
                raise ReviewError("cleanup_failed", "private Kiro session may remain", {
                    "state_dir": str(state), "work_dir": str(work),
                    "primary_error_kind": getattr(primary, "error_kind", None),
                }) from exc
        lifecycle.write_stdout_bytes((review + "\n").encode("utf-8"))
        return 0
    except BaseException as exc:
        if isinstance(exc, subprocess.TimeoutExpired):
            kind = "kiro_timeout"
        elif isinstance(exc, KeyboardInterrupt):
            kind = "interrupted"
        elif isinstance(exc, OSError):
            kind = "kiro_process"
        else:
            kind = getattr(exc, "error_kind", "kiro_protocol")
        error = {"state": "failed", "error_kind": kind}
        if isinstance(exc, ReviewError):
            error.update(exc.details, error=str(exc))
        else:
            error["error"] = type(exc).__name__
            if isinstance(exc, OSError):
                error["os_error"] = getattr(exc, "winerror", None) or exc.errno
        if kind == "quota_exceeded":
            error.update(quota_limited=True, prompt_sha256=args.expected_prompt_sha256)
        print(json.dumps(error), file=sys.stderr)
        return 1


def main():
    parser = shared.JsonArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    review = commands.add_parser("run")
    review.add_argument("--prompt-base64-stdin", action="store_true", required=True)
    review.add_argument("--expected-prompt-sha256", required=True)
    review.add_argument("--model", type=review_config.validate_model, required=True)
    review.add_argument("--effort", choices=review_config.EFFORTS["kiro-cli"], required=True)
    review.add_argument("--timeout", type=int, default=1800)
    review.set_defaults(func=run)
    sweep = commands.add_parser("sweep")
    sweep.add_argument("--older-than", type=int, default=86400)
    sweep.set_defaults(func=shared.sweep_review)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
