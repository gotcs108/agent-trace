"""Example 2: an agent run blocked by Cloudflare Turnstile.

Shows how antibot_detected + session_end reason combine to make this
session classifiable in aggregate (e.g., "what % of runs are blocked
by Turnstile this week").
"""

import time
from agent_trace import Tracer

with Tracer(
    task="Fetch usage data from utility-portal.example.com",
    agent_engine="claude",
    model="claude-opus-4-7",
    browser="playwright",
    browser_version="1.42",
) as t:
    t.step("Navigate to portal login")
    t.nav("about:blank", "https://utility-portal.example.com/login", trigger="user")
    t.screenshot("step0.png", trigger="step_end")
    time.sleep(0.02)
    t.step_end()

    t.step("Detect Cloudflare challenge on page load")
    t.antibot_detected(
        vendor="cloudflare_turnstile",
        confidence=0.96,
        signal="iframe[src*='challenges.cloudflare.com'] present in DOM",
        url="https://utility-portal.example.com/login",
    )
    t.screenshot("step1_challenge.png", trigger="manual")
    time.sleep(0.02)
    t.step_end(result="error", tool_result_summary="Challenge detected, cannot proceed")

    t.step("Attempt waiting for auto-solve")
    time.sleep(0.05)
    t.error(
        type="timeout",
        message="Cloudflare challenge did not auto-resolve after 30s",
        recoverable=False,
    )
    t.step_end(result="error")

    t.end(
        status="failed",
        reason="antibot_blocked_cloudflare_turnstile",
        summary="Login page protected by Cloudflare Turnstile; challenge did not "
                "auto-solve and the agent has no captcha-solving capability configured.",
    )

print(f"Trace written to: {t.path}")
