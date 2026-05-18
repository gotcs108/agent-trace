"""agent-trace — structured trace schema for AI agent browser sessions.

See SPEC.md for the on-disk format. Quickstart:

    from agent_trace import Tracer

    with Tracer(task="Log in and fetch invoice", model="claude-opus-4-7") as t:
        t.step("Navigate to login page")
        t.nav("about:blank", "https://example.com/login", trigger="user")
        t.click("#login-btn", text="Log In")
        t.type("#email", "user@example.com")
        t.type("#password", "***", redact=True)
        t.submit("form#login")
        t.login_failed(reason="invalid_credentials", evidence="text: Invalid password")
        t.end(status="failed", reason="login_failed_invalid_credentials")

The trace lands at ./traces/<session_id>.jsonl. Replay with:

    from agent_trace import load_trace, summarize
    print(summarize(load_trace("traces/<session_id>.jsonl")))
"""

from agent_trace.tracer import Tracer
from agent_trace.replay import load_trace, summarize

__version__ = "0.1.0"
__all__ = ["Tracer", "load_trace", "summarize", "__version__"]
