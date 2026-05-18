"""The Tracer context manager and event emit methods.

Writes JSONL to ./traces/<session_id>.jsonl. No external dependencies.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import Any, Optional


VALID_END_STATUSES = {"success", "failed", "aborted"}

VALID_ANTIBOT_VENDORS = {
    "cloudflare_turnstile", "recaptcha_v2", "recaptcha_v3", "hcaptcha",
    "akamai", "datadome", "imperva", "perimeterx", "kasada", "custom",
}

VALID_LOGIN_FAILED_REASONS = {
    "invalid_credentials", "mfa_required", "captcha",
    "account_locked", "rate_limited", "unknown",
}


class Tracer:
    """Records a browser-agent session to a JSONL trace file.

    Designed to be wrapped around an agent run; emits one event per significant
    action. Sensitive values (passwords, tokens) must be passed with redact=True.
    """

    def __init__(
        self,
        task: str,
        model: str,
        browser: str = "unknown",
        starting_url: str = "about:blank",
        agent_engine: str = "unknown",
        browser_version: str = "unknown",
        traces_dir: str = "traces",
        session_id: Optional[str] = None,
    ):
        self.session_id = session_id or str(uuid.uuid4())
        self.task = task
        self.step_idx = -1
        self._step_t0: Optional[float] = None
        self._step_plan: Optional[str] = None
        self._ended = False

        Path(traces_dir).mkdir(parents=True, exist_ok=True)
        self._path = Path(traces_dir) / f"{self.session_id}.jsonl"
        self._artifacts_dir = Path(traces_dir) / self.session_id
        self._f = open(self._path, "a", encoding="utf-8", buffering=1)

        self._emit("session_start", -1, {
            "agent": {"engine": agent_engine, "model": model},
            "browser": {"engine": browser, "version": browser_version},
            "task": task,
            "starting_url": starting_url,
        })

    # --- core lifecycle -------------------------------------------------------

    def __enter__(self) -> "Tracer":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if not self._ended:
            if exc is not None:
                self.error(type="unknown", message=f"{exc_type.__name__}: {exc}",
                           recoverable=False)
                self.end(status="failed", reason="unknown_failure",
                         summary=f"Uncaught exception: {exc_type.__name__}")
            else:
                self.end(status="success", reason="success",
                         summary="Session ended without explicit end() call")
        self._f.close()

    def end(self, status: str, reason: str = "", summary: str = "") -> None:
        """Mark the session ended. Called automatically on context exit if you forget."""
        if self._ended:
            return
        if status not in VALID_END_STATUSES:
            raise ValueError(f"status must be one of {VALID_END_STATUSES}, got {status!r}")
        self._emit("session_end", -1, {"status": status, "reason": reason, "summary": summary})
        self._ended = True

    @property
    def path(self) -> Path:
        return self._path

    @property
    def artifacts_dir(self) -> Path:
        return self._artifacts_dir

    # --- agent reasoning ------------------------------------------------------

    def step(self, plan: str, tool_call: Optional[dict] = None) -> None:
        """Begin a new agent reasoning step. Auto-emits step_end on next step()."""
        if self._step_t0 is not None:
            self._auto_step_end("ok")
        self.step_idx += 1
        self._step_t0 = time.time()
        self._step_plan = plan
        self._emit("step_start", self.step_idx, {
            "plan": plan,
            "tool_call": tool_call or {},
        })

    def step_end(self, result: str = "ok", tool_result_summary: str = "") -> None:
        """Explicitly close the current step. Optional — auto-emitted on next step()."""
        if self._step_t0 is None:
            return
        duration_ms = int((time.time() - self._step_t0) * 1000)
        self._emit("step_end", self.step_idx, {
            "result": result,
            "duration_ms": duration_ms,
            "tool_result_summary": tool_result_summary,
        })
        self._step_t0 = None
        self._step_plan = None

    def _auto_step_end(self, result: str) -> None:
        self.step_end(result=result, tool_result_summary="(auto-closed)")

    def llm_call(self, model: str, input_tokens: int, output_tokens: int,
                 latency_ms: int, cost_usd: float = 0.0,
                 cached_input_tokens: int = 0) -> None:
        self._emit("llm_call", self.step_idx, {
            "model": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cached_input_tokens": cached_input_tokens,
            "latency_ms": latency_ms,
            "cost_usd": cost_usd,
        })

    # --- browser actions ------------------------------------------------------

    def nav(self, from_url: str, to_url: str, trigger: str = "user") -> None:
        self._emit("nav", self.step_idx, {
            "from_url": from_url, "to_url": to_url, "trigger": trigger,
        })

    def click(self, selector: str, text: str = "",
              x: Optional[int] = None, y: Optional[int] = None) -> None:
        data: dict[str, Any] = {"selector": selector, "text": text}
        if x is not None:
            data["x"] = x
        if y is not None:
            data["y"] = y
        self._emit("click", self.step_idx, data)

    def type(self, selector: str, value: str, redact: bool = False) -> None:
        if redact:
            self._emit("type", self.step_idx, {"selector": selector, "redacted": True})
        else:
            self._emit("type", self.step_idx,
                       {"selector": selector, "value": value, "redacted": False})

    def submit(self, form_selector: str) -> None:
        self._emit("submit", self.step_idx, {"form_selector": form_selector})

    def extract(self, query: str, result_count: int, sample: Optional[list] = None) -> None:
        self._emit("extract", self.step_idx, {
            "query": query,
            "result_count": result_count,
            "sample": (sample or [])[:5],
        })

    def screenshot(self, path: str, width: Optional[int] = None,
                   height: Optional[int] = None, trigger: str = "manual") -> None:
        data: dict[str, Any] = {"path": path, "trigger": trigger}
        if width is not None:
            data["width"] = width
        if height is not None:
            data["height"] = height
        self._emit("screenshot", self.step_idx, data)

    def dom_snapshot(self, path: str, size_bytes: int, hash_sha256: str = "") -> None:
        self._emit("dom_snapshot", self.step_idx, {
            "path": path, "size_bytes": size_bytes, "hash_sha256": hash_sha256,
        })

    # --- failure-mode events --------------------------------------------------

    def antibot_detected(self, vendor: str, confidence: float,
                         signal: str = "", url: str = "") -> None:
        if vendor not in VALID_ANTIBOT_VENDORS:
            # Accept anyway but tag — schema allows "custom"
            vendor = "custom" if vendor == "" else vendor
        self._emit("antibot_detected", self.step_idx, {
            "vendor": vendor, "confidence": confidence,
            "signal": signal, "url": url,
        })

    def login_attempt(self, provider: str = "form") -> None:
        self._emit("login_attempt", self.step_idx, {"provider": provider})

    def login_success(self, evidence: str = "") -> None:
        self._emit("login_success", self.step_idx, {"evidence": evidence})

    def login_failed(self, reason: str, evidence: str = "") -> None:
        if reason not in VALID_LOGIN_FAILED_REASONS:
            raise ValueError(
                f"reason must be one of {VALID_LOGIN_FAILED_REASONS}, got {reason!r}")
        self._emit("login_failed", self.step_idx, {
            "reason": reason, "evidence": evidence,
        })

    def mfa_prompt(self, type: str = "unknown") -> None:
        self._emit("mfa_prompt", self.step_idx, {"type": type})

    def mfa_submitted(self, type: str = "unknown") -> None:
        self._emit("mfa_submitted", self.step_idx, {"type": type})

    # --- errors ---------------------------------------------------------------

    def error(self, type: str, message: str,
              recoverable: bool = False, stack: str = "") -> None:
        data: dict[str, Any] = {
            "type": type, "message": message, "recoverable": recoverable,
        }
        if stack:
            data["stack"] = stack
        self._emit("error", self.step_idx, data)

    def network_request(self, method: str, url: str, status: int,
                        duration_ms: int) -> None:
        self._emit("network_request", self.step_idx, {
            "method": method, "url": url, "status": status, "duration_ms": duration_ms,
        })

    # --- internals ------------------------------------------------------------

    def _emit(self, event_type: str, step_idx: int, data: dict) -> None:
        event = {
            "ts": round(time.time(), 3),
            "session_id": self.session_id,
            "step_idx": step_idx,
            "event_type": event_type,
            "data": data,
        }
        self._f.write(json.dumps(event, ensure_ascii=False) + "\n")
