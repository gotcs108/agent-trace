"""Example 1: a login that fails on bad credentials.

Run:
    python examples/01_invalid_credentials.py

Then:
    python -m agent_trace.cli traces/<session_id>.jsonl
"""

import time
from agent_trace import Tracer

with Tracer(
    task="Log in to example.com and download the latest invoice",
    agent_engine="claude",
    model="claude-opus-4-7",
    browser="playwright",
    browser_version="1.42",
    starting_url="about:blank",
) as t:

    t.step("Navigate to the login page",
           tool_call={"name": "navigate", "arguments": {"url": "https://example.com/login"}})
    t.nav("about:blank", "https://example.com/login", trigger="user")
    t.screenshot("step0.png", width=1280, height=800, trigger="step_end")
    time.sleep(0.05)
    t.step_end(result="ok", tool_result_summary="Page loaded, login form visible")

    t.step("Fill in email and password",
           tool_call={"name": "fill_form", "arguments": {"email": "...", "password": "..."}})
    t.type("input#email", "user@example.com")
    t.type("input#password", "wrong-password", redact=True)
    t.llm_call(model="claude-opus-4-7", input_tokens=4200, output_tokens=180,
               cached_input_tokens=3500, latency_ms=900, cost_usd=0.012)
    time.sleep(0.05)
    t.step_end(result="ok", tool_result_summary="Form filled")

    t.step("Submit the login form")
    t.login_attempt(provider="form")
    t.submit("form#login")
    t.nav("https://example.com/login", "https://example.com/login?error=1", trigger="redirect")
    t.screenshot("step2_after_submit.png", trigger="step_end")
    t.login_failed(
        reason="invalid_credentials",
        evidence="Page contains text: 'Invalid email or password'",
    )
    time.sleep(0.05)
    t.step_end(result="error", tool_result_summary="Login rejected — bad credentials")

    t.end(
        status="failed",
        reason="login_failed_invalid_credentials",
        summary="Submitted credentials were rejected by example.com. No retry attempted.",
    )

print(f"Trace written to: {t.path}")
