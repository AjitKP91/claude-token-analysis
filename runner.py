"""Core runner: invokes claude CLI and captures structured output."""

import json
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from config import MAX_BUDGET_PER_CALL


@dataclass
class RunResult:
    response_text: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0
    total_cost_usd: float = 0.0
    duration_ms: int = 0
    model: str = ""
    session_id: str = ""
    success: bool = True
    error: str = ""
    raw_json: dict = field(default_factory=dict)


class ClaudeRunner:
    """Invokes claude CLI in one-shot mode and parses results."""

    def __init__(self, total_budget: float = 5.0):
        self.total_spent = 0.0
        self.total_budget = total_budget

    def run(
        self,
        prompt: str,
        *,
        cwd: Path,
        model: str = "sonnet",
        effort: str | None = None,
        allowed_tools: str | None = None,
        max_turns: int = 5,
        resume_session: str | None = None,
        session_id: str | None = None,
        skip_permissions: bool = False,
    ) -> RunResult:
        if self.total_spent >= self.total_budget:
            return RunResult(
                success=False, error=f"Total budget exceeded (${self.total_spent:.2f})"
            )

        cmd = [
            "claude",
            "-p", prompt,
            "--output-format", "json",
            "--model", model,
            "--verbose",
        ]

        if resume_session:
            cmd.extend(["--resume", resume_session])
        elif session_id:
            cmd.extend(["--session-id", session_id])

        if skip_permissions:
            cmd.append("--dangerously-skip-permissions")

        if effort:
            cmd.extend(["--effort", effort])

        if allowed_tools:
            cmd.extend(["--allowedTools", allowed_tools])

        start = time.time()
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(cwd),
                capture_output=True,
                text=True,
                timeout=120,
            )
        except subprocess.TimeoutExpired:
            return RunResult(success=False, error="Timeout (120s)")
        except FileNotFoundError:
            return RunResult(success=False, error="claude CLI not found")

        elapsed_ms = int((time.time() - start) * 1000)

        if proc.returncode != 0 and not proc.stdout.strip():
            return RunResult(
                success=False,
                error=f"Exit code {proc.returncode}: {proc.stderr[:500]}",
                duration_ms=elapsed_ms,
            )

        return self._parse_output(proc.stdout, elapsed_ms)

    def _parse_output(self, stdout: str, duration_ms: int) -> RunResult:
        try:
            data = json.loads(stdout)
        except json.JSONDecodeError:
            return RunResult(
                success=True,
                response_text=stdout[:2000],
                duration_ms=duration_ms,
            )

        # Output is a JSON array of events — find the "result" entry
        if isinstance(data, list):
            result_entry = None
            for entry in data:
                if isinstance(entry, dict) and entry.get("type") == "result":
                    result_entry = entry
                    break
            if result_entry is None:
                return RunResult(
                    success=False,
                    error="No result entry in JSON output",
                    duration_ms=duration_ms,
                    raw_json=data,
                )
            data = result_entry

        result = RunResult(
            duration_ms=duration_ms,
            raw_json=data,
        )

        # Check for errors
        if data.get("is_error"):
            result.success = False
            result.error = data.get("result", "Unknown error")

        # Extract response text
        result.response_text = data.get("result", "")

        # Extract token usage
        usage = data.get("usage", {})
        result.input_tokens = usage.get("input_tokens", 0)
        result.output_tokens = usage.get("output_tokens", 0)
        result.cache_read_input_tokens = usage.get("cache_read_input_tokens", 0)
        result.cache_creation_input_tokens = usage.get("cache_creation_input_tokens", 0)

        # Cost
        result.total_cost_usd = data.get("total_cost_usd", 0.0)
        self.total_spent += result.total_cost_usd

        # Model and session
        result.model = data.get("model", "")
        result.session_id = data.get("session_id", "")

        return result
