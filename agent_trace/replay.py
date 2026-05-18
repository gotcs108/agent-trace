"""Read a trace file and produce a human-readable summary.

Goal: a slack-able output that lets someone debug a failed agent run in
under 30 seconds. Not a UI — just stdout text.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable


def load_trace(path: str | Path) -> list[dict]:
    """Load a JSONL trace into a list of events. Drops malformed lines."""
    events = []
    with open(path, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                # Last line of a crashed session is often truncated. Skip it.
                if lineno != _count_lines(path):
                    raise ValueError(f"Malformed JSON at line {lineno}: {line[:80]}")
    return events


def _count_lines(path: str | Path) -> int:
    with open(path, "r", encoding="utf-8") as f:
        return sum(1 for _ in f)


def summarize(events: list[dict]) -> str:
    """Return a multi-line human-readable view of the session."""
    if not events:
        return "(empty trace)"

    out: list[str] = []
    session_start = _first(events, "session_start")
    session_end = _first(events, "session_end")

    if session_start:
        d = session_start["data"]
        out.append(f"Session {session_start['session_id']}")
        out.append(f"  Task:    {d.get('task', '?')}")
        agent = d.get("agent", {})
        browser = d.get("browser", {})
        out.append(f"  Agent:   {agent.get('engine','?')} / {agent.get('model','?')}")
        out.append(f"  Browser: {browser.get('engine','?')} {browser.get('version','')}".rstrip())
        out.append(f"  Start:   {d.get('starting_url','?')}")

    if session_end:
        d = session_end["data"]
        out.append(f"  Status:  {d.get('status','?')}  ({d.get('reason','')})")
        if d.get("summary"):
            out.append(f"  Summary: {d['summary']}")

    out.append("")
    out.append("Steps:")
    step_blocks = _group_by_step(events)
    for step_idx, step_events in sorted(step_blocks.items()):
        if step_idx == -1:
            continue
        out.extend(_render_step(step_idx, step_events))

    # Session-level events (llm_call, errors, antibot at -1)
    misc = step_blocks.get(-1, [])
    misc_non_lifecycle = [e for e in misc if e["event_type"] not in ("session_start", "session_end")]
    if misc_non_lifecycle:
        out.append("")
        out.append("Session-level events:")
        for e in misc_non_lifecycle:
            out.append(f"  {_render_event(e)}")

    # Totals
    out.append("")
    out.extend(_render_totals(events))

    return "\n".join(out)


def _first(events: list[dict], event_type: str) -> dict | None:
    return next((e for e in events if e["event_type"] == event_type), None)


def _group_by_step(events: list[dict]) -> dict[int, list[dict]]:
    groups: dict[int, list[dict]] = {}
    for e in events:
        groups.setdefault(e["step_idx"], []).append(e)
    return groups


def _render_step(step_idx: int, events: list[dict]) -> list[str]:
    start = next((e for e in events if e["event_type"] == "step_start"), None)
    end = next((e for e in events if e["event_type"] == "step_end"), None)
    body = [e for e in events if e["event_type"] not in ("step_start", "step_end")]

    lines = []
    if start:
        plan = start["data"].get("plan", "")
        lines.append(f"  [{step_idx}] {plan}")
    else:
        lines.append(f"  [{step_idx}] (no step_start)")
    for e in body:
        lines.append(f"      · {_render_event(e)}")
    if end:
        d = end["data"]
        dur = d.get("duration_ms", "?")
        result = d.get("result", "?")
        lines.append(f"      → {result} in {dur}ms")
    return lines


def _render_event(e: dict) -> str:
    t = e["event_type"]
    d = e["data"]
    if t == "nav":
        return f"nav: {d.get('from_url','')} → {d.get('to_url','')}  ({d.get('trigger','?')})"
    if t == "click":
        return f"click: {d.get('selector','')} [{d.get('text','')}]"
    if t == "type":
        if d.get("redacted"):
            return f"type: {d.get('selector','')} = <redacted>"
        return f"type: {d.get('selector','')} = {d.get('value','')!r}"
    if t == "submit":
        return f"submit: {d.get('form_selector','')}"
    if t == "extract":
        return f"extract: {d.get('query','')} → {d.get('result_count','?')} items"
    if t == "screenshot":
        return f"screenshot: {d.get('path','')}"
    if t == "dom_snapshot":
        return f"dom: {d.get('path','')} ({d.get('size_bytes','?')} bytes)"
    if t == "antibot_detected":
        return f"ANTIBOT: {d.get('vendor','?')} (conf {d.get('confidence','?')}) — {d.get('signal','')}"
    if t == "login_attempt":
        return f"login_attempt: {d.get('provider','?')}"
    if t == "login_success":
        return f"LOGIN_SUCCESS — {d.get('evidence','')}"
    if t == "login_failed":
        return f"LOGIN_FAILED: {d.get('reason','?')} — {d.get('evidence','')}"
    if t == "mfa_prompt":
        return f"MFA_PROMPT: {d.get('type','?')}"
    if t == "mfa_submitted":
        return f"mfa_submitted: {d.get('type','?')}"
    if t == "error":
        rec = "(recoverable)" if d.get("recoverable") else "(fatal)"
        return f"ERROR {rec}: {d.get('type','?')} — {d.get('message','')}"
    if t == "llm_call":
        return (f"llm: {d.get('model','?')} "
                f"in={d.get('input_tokens','?')} (cached={d.get('cached_input_tokens',0)}) "
                f"out={d.get('output_tokens','?')} "
                f"{d.get('latency_ms','?')}ms ${d.get('cost_usd',0):.4f}")
    if t == "network_request":
        return f"net: {d.get('method','?')} {d.get('url','')} → {d.get('status','?')} ({d.get('duration_ms','?')}ms)"
    return f"{t}: {json.dumps(d, ensure_ascii=False)}"


def _render_totals(events: list[dict]) -> list[str]:
    counts: dict[str, int] = {}
    for e in events:
        counts[e["event_type"]] = counts.get(e["event_type"], 0) + 1

    total_llm_input = sum(e["data"].get("input_tokens", 0)
                          for e in events if e["event_type"] == "llm_call")
    total_llm_output = sum(e["data"].get("output_tokens", 0)
                           for e in events if e["event_type"] == "llm_call")
    total_cost = sum(e["data"].get("cost_usd", 0.0)
                     for e in events if e["event_type"] == "llm_call")
    steps = counts.get("step_start", 0)
    errors = counts.get("error", 0)
    antibots = counts.get("antibot_detected", 0)

    lines = ["Totals:"]
    lines.append(f"  steps={steps}  errors={errors}  antibot_events={antibots}")
    if total_llm_input or total_llm_output:
        lines.append(f"  llm_tokens: in={total_llm_input}  out={total_llm_output}"
                     f"  cost=${total_cost:.4f}")
    return lines
