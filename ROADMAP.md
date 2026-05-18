# Roadmap

## v0.1 — what shipped
- Trace schema spec ([SPEC.md](./SPEC.md))
- Python `Tracer` with all event types from the spec
- JSONL on-disk format with crash-safe append
- CLI replay (`agent-trace <file.jsonl>` → human-readable summary)
- Two example agent runs
- Pytest smoke tests covering roundtrip + redaction + auto-end on exception

## v0.2 — make it useful for one real agent run
- **browser-use adapter.** Wrap a `BrowserSession` so `Tracer` events emit automatically for each step. Goal: one-line install.
- **Playwright adapter.** `playwright.context.on("request"|"response"|"page")` → trace events.
- **Auto-screenshot on step_end.** Optional flag. Most useful for failure forensics.
- **DOM diff on `dom_snapshot`.** Don't store the full HTML twice when adjacent snapshots differ by 1%.

## v0.3 — aggregate, not just single-run
- **`agent-trace stats <dir>/`** — given a directory of JSONL files, output:
  - failure mode distribution (`session_end.reason` histogram)
  - antibot-vendor distribution
  - per-step cost / latency / error-rate
  - regression detection (is this week's failure mix worse than last week's?)
- **DuckDB export.** Already works ad-hoc by pointing duckdb at the JSONL — make it first-class.
- **Slack-able report.** `agent-trace report --since 7d --slack` posts a digest to a webhook.

## v0.4 — replay UI (the hard one)
- Local-first web UI that opens a single trace and lets you scrub through steps with screenshots side-by-side.
- No backend. Read JSONL + artifacts from disk, render in browser via fetch().
- Probably built on top of an existing trace viewer rather than from scratch. Candidates: rrweb player, playwright trace viewer (forked).

## v0.5 — schema v1
- Stabilize. No more breaking changes after this.
- Decide on:
  - Whether `screenshot` paths are absolute, relative-to-trace, or content-addressed
  - Whether `llm_call` belongs at session-level or always tied to a step
  - Whether to add a `tags: dict` field on session_start for user-supplied metadata
  - Whether `agent_decision` errors should be their own event type (`agent_replan` or similar)

## Open design questions
- **How to handle multi-tab / multi-page sessions?** Currently the schema assumes one logical session, but real browser sessions open new tabs. Possible: add a `tab_id` to events that need it, default `"main"`.
- **Streaming consumers.** Some users will want to tail a trace as it's being written and react in real time. JSONL supports this naturally — but the schema needs to guarantee event ordering within a session.
- **Cross-language clients.** Python is v0. A TS/JS client matters because half the browser-automation ecosystem is TS. Open question whether to publish a JSON Schema file and let the community generate clients vs. ship a maintained TS port.

## Anti-roadmap (things we won't build)
- **Centralized SaaS backend.** The whole point is that this works locally with `tail`/`grep`/`jq`. The moment it needs an account it loses what makes it useful.
- **Auto-redaction by regex.** Pattern matching for emails/credit-card numbers in `type` events looks helpful but produces false confidence. User passes `redact=True` explicitly or it's not redacted.
- **Trace mutation API.** Once written, traces are append-only and immutable. Edit-in-place creates a class of bugs we don't want to debug.
- **Replacing OpenTelemetry.** Different audience. We can export to OTel for users who want it; we won't replace it.

## How to contribute
- File issues for schema gaps. "I hit a failure mode that doesn't have an event type" is the highest-priority feedback at this stage.
- Adapters for new agent frameworks → contributions welcome under `agent_trace/integrations/`.
- New `session_end.reason` tags → propose in an issue; we'll batch into the next schema version bump.
