"""Smoke test: write a trace, read it back, verify structure + content."""

import json
from pathlib import Path

from agent_trace import Tracer, load_trace, summarize


def test_basic_roundtrip(tmp_path):
    traces_dir = tmp_path / "traces"
    with Tracer(
        task="test task",
        model="claude-opus-4-7",
        agent_engine="claude",
        browser="playwright",
        traces_dir=str(traces_dir),
    ) as t:
        t.step("Step one", tool_call={"name": "navigate", "arguments": {"url": "x"}})
        t.nav("about:blank", "https://example.com", trigger="user")
        t.click("#btn", text="Submit")
        t.type("#email", "a@b.com")
        t.type("#password", "secret", redact=True)
        t.step_end()

        t.step("Step two")
        t.antibot_detected("cloudflare_turnstile", 0.9, "iframe present")
        t.login_failed(reason="captcha", evidence="cf challenge")
        t.step_end(result="error")

        t.end(status="failed", reason="antibot_blocked_cloudflare_turnstile",
              summary="blocked by cf")

    events = load_trace(t.path)

    # session_start, step_start, nav, click, type, type, step_end,
    # step_start, antibot_detected, login_failed, step_end, session_end
    types = [e["event_type"] for e in events]
    assert types[0] == "session_start"
    assert types[-1] == "session_end"
    assert "antibot_detected" in types
    assert "login_failed" in types

    # password should be redacted
    type_events = [e for e in events if e["event_type"] == "type"]
    assert any(e["data"].get("redacted") for e in type_events)
    assert all("value" not in e["data"]
               for e in type_events if e["data"].get("redacted"))

    # session_end status
    end = next(e for e in events if e["event_type"] == "session_end")
    assert end["data"]["status"] == "failed"
    assert end["data"]["reason"] == "antibot_blocked_cloudflare_turnstile"

    # summarize doesn't crash + contains key facts
    summary = summarize(events)
    assert "test task" in summary
    assert "ANTIBOT" in summary
    assert "LOGIN_FAILED" in summary
    assert "<redacted>" in summary


def test_unclosed_session_auto_ends(tmp_path):
    """If user forgets to call end(), context exit auto-ends as success."""
    traces_dir = tmp_path / "traces"
    with Tracer(task="t", model="m", traces_dir=str(traces_dir)) as t:
        t.step("only step")
        t.click("#x")
        # no t.end() call

    events = load_trace(t.path)
    assert events[-1]["event_type"] == "session_end"
    assert events[-1]["data"]["status"] == "success"


def test_exception_marks_session_failed(tmp_path):
    traces_dir = tmp_path / "traces"
    try:
        with Tracer(task="t", model="m", traces_dir=str(traces_dir)) as t:
            t.step("boom")
            raise RuntimeError("simulated crash")
    except RuntimeError:
        pass

    events = load_trace(t.path)
    end = next(e for e in events if e["event_type"] == "session_end")
    assert end["data"]["status"] == "failed"
    err = next(e for e in events if e["event_type"] == "error")
    assert "simulated crash" in err["data"]["message"]
