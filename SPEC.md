# Trace Schema v0

A structured event format for AI-agent browser sessions. Built for two purposes:

1. **Post-hoc debugging** — replay an agent run step-by-step without re-running it.
2. **Failure classification** — distinguish "agent made wrong decision" from "site changed" from "antibot blocked us" from "credentials wrong."

Existing alternatives (playwright trace, browser-use logs, OpenTelemetry spans) capture *what the browser did*. This schema captures *what the agent meant to do and what happened*, with first-class semantic event types for the failure modes that actually matter when running agents in production.

## On-disk format

One file per session. JSONL (one JSON object per line). UTF-8. Append-only during recording.

Filename convention: `<session_id>.jsonl` where `session_id` is a UUIDv4.

Sidecar artifacts (screenshots, DOM snapshots) live in `<session_id>/` directory, referenced from events by relative path.

## Common envelope

Every event has these fields:

```json
{
  "ts": 1716000000.123,
  "session_id": "uuid",
  "step_idx": 7,
  "event_type": "<one of the types below>",
  "data": { ... }
}
```

- `ts` — float, unix epoch seconds with millisecond precision
- `session_id` — UUIDv4, stable across the whole session
- `step_idx` — int, which agent reasoning step this event belongs to. `-1` for session-level events that aren't tied to a step.
- `event_type` — one of the enum values below
- `data` — type-specific, see below

## Event types

### Session lifecycle

**`session_start`** — first event in every trace.
```json
{"agent": {"engine": "claude", "model": "claude-opus-4-7"},
 "browser": {"engine": "playwright", "version": "1.42"},
 "task": "Log into example.com and fetch latest invoice",
 "starting_url": "about:blank"}
```

**`session_end`** — last event. Always present, even on crash (best-effort).
```json
{"status": "success" | "failed" | "aborted",
 "reason": "<short tag, see Status reasons below>",
 "summary": "1 paragraph free text"}
```

### Agent reasoning

**`step_start`** — agent begins a reasoning step.
```json
{"plan": "Click the login button, then wait for password field",
 "tool_call": {"name": "click", "arguments": {"selector": "#login-btn"}}}
```

**`step_end`** — step finished.
```json
{"result": "ok" | "error",
 "duration_ms": 1234,
 "tool_result_summary": "Clicked successfully, navigated to /login"}
```

**`llm_call`** — model invocation. Emitted by the agent harness, not the browser.
```json
{"model": "claude-opus-4-7",
 "input_tokens": 12345,
 "output_tokens": 678,
 "cached_input_tokens": 10000,
 "latency_ms": 2400,
 "cost_usd": 0.04}
```

### Browser actions (semantic)

**`nav`** — URL change.
```json
{"from_url": "about:blank",
 "to_url": "https://example.com/login",
 "trigger": "user" | "redirect" | "js" | "history"}
```

**`click`** — element clicked.
```json
{"selector": "button#login",
 "text": "Log In",
 "x": 412, "y": 287}
```

**`type`** — text typed into element. Sensitive fields MUST set `"redacted": true` and omit value.
```json
{"selector": "input#email",
 "value": "user@example.com",
 "redacted": false}
```

**`submit`** — form submitted.
```json
{"form_selector": "form#login"}
```

**`extract`** — data pulled from page.
```json
{"query": "selector or XPath or natural-language description",
 "result_count": 12,
 "sample": ["first item", "second item"]}
```

**`screenshot`** — image captured. Image stored as sidecar artifact.
```json
{"path": "<session_id>/step7_before.png",
 "width": 1280, "height": 800,
 "trigger": "step_start" | "step_end" | "error" | "manual"}
```

**`dom_snapshot`** — full DOM dump.
```json
{"path": "<session_id>/step7.html",
 "size_bytes": 124000,
 "hash_sha256": "<hex>"}
```

### Failure-mode events (the differentiated part)

**`antibot_detected`** — vendor-specific detection signal.
```json
{"vendor": "cloudflare_turnstile" | "recaptcha_v2" | "recaptcha_v3" | "hcaptcha"
        | "akamai" | "datadome" | "imperva" | "perimeterx" | "kasada" | "custom",
 "confidence": 0.92,
 "signal": "Detected challenge iframe at #cf-challenge",
 "url": "https://example.com/login"}
```

**`login_attempt`** — credentials submitted.
```json
{"provider": "form" | "sso_google" | "sso_microsoft" | "magic_link" | "passkey"}
```

**`login_success`** — confirmed signed in (by URL change, cookie, or extracted text).
```json
{"evidence": "url_changed_to_/dashboard" | "cookie_set" | "text_match"}
```

**`login_failed`** — login attempt rejected.
```json
{"reason": "invalid_credentials" | "mfa_required" | "captcha"
          | "account_locked" | "rate_limited" | "unknown",
 "evidence": "Page contains 'Invalid email or password'"}
```

**`mfa_prompt`** — second-factor surface detected.
```json
{"type": "sms" | "email" | "totp" | "push" | "security_questions" | "unknown"}
```

**`mfa_submitted`** — second-factor answered.
```json
{"type": "sms" | "email" | "totp" | "push"}
```

### Errors

**`error`** — anything unexpected. Use freely.
```json
{"type": "timeout" | "network" | "selector_not_found" | "element_not_interactable"
        | "navigation_failed" | "agent_decision" | "unknown",
 "message": "Selector #login-btn not found after 30s",
 "recoverable": true,
 "stack": "optional, only if exception"}
```

**`network_request`** — opt-in, off by default (high volume).
```json
{"method": "POST",
 "url": "https://example.com/api/login",
 "status": 200,
 "duration_ms": 412}
```

## Status reasons for `session_end`

Standard tags so failure classification has a vocabulary:

- `success` — task completed as intended
- `login_failed_invalid_credentials`
- `login_failed_mfa_required`
- `login_failed_captcha`
- `login_failed_account_locked`
- `antibot_blocked_<vendor>` — e.g. `antibot_blocked_cloudflare_turnstile`
- `site_changed` — agent detected unexpected page structure
- `agent_loop` — agent stuck repeating same step
- `agent_timeout`
- `agent_aborted` — user/orchestrator killed it
- `network_error`
- `unknown_failure`

## Versioning

This file is `v0`. Schema is unstable until v1. Breaking changes are allowed in v0.x; we'll annotate them in `CHANGELOG.md`.

The schema version is implicit in the `agent-trace` library version that wrote the file. Future versions may add a `schema_version` field to `session_start`.

## Non-goals

- **Replacing playwright trace.** This sits above it. A trace can reference a `playwright-trace.zip` artifact.
- **Replacing OpenTelemetry.** Different audience: this is for debugging agent runs, not for service-mesh observability.
- **Storing video.** Screenshots only. If you need video, capture it separately and reference by path in `session_start`.
- **Real-time streaming.** v0 assumes write-then-read. Streaming consumer support is a v1 candidate.

## Why JSONL not parquet/protobuf

- Human-readable in `tail -f`
- Append-only crash safety (partial line = drop last line, rest is fine)
- Easy to grep/jq for one-off forensics
- Easy to load into pandas/duckdb when you want aggregate analysis

We'll add parquet/proto exporters when there's demand. Don't optimize storage before there's data to optimize.
