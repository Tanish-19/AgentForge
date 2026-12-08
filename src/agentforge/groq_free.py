"""Groq Free-plan setup, credential loading and conservative qualification pacing."""

import math
import os
import re
import stat
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from time import sleep, time



ENDPOINT = "https://api.groq.com/openai/v1"
CANDIDATES = ("openai/gpt-oss-20b", "qwen/qwen3.8-27b", "openai/gpt-oss-120b")
RETRY_POLICY = "groq-429-once-v1"
PACING_POLICY = "groq-rolling-4800tpm-v1"


def credential(path: Path = Path(".env")) -> str:
    key = os.environ.get("GROQ_API_KEY", "").strip()
    confirmed = os.environ.get("GROQ_FREE_TIER_CONFIRMED")
    if (not key or confirmed is None) and path.exists():
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, encoding="utf-8") as stream:
            details = os.fstat(stream.fileno())
            if (not stat.S_ISREG(details.st_mode) or details.st_uid != os.getuid()
                    or details.st_mode & 0o077):
                raise ValueError("Groq .env must be a regular file owned by you with owner-only permissions")
            # Treat the file as data and never expand or execute values.
            import io

            lines = stream.read(16_385)
            if len(lines) > 16_384:
                raise ValueError("Groq .env is unexpectedly large")
            # Parse only the two recognized standalone assignments. Suppress dotenv
            # parser logging by validating input syntax without logging its values.
            from dotenv.parser import parse_stream
            settings = {}
            for item in parse_stream(io.StringIO(lines)):
                if item.error:
                    raise ValueError("Invalid dotenv syntax")
                if item.key in {"GROQ_API_KEY", "GROQ_FREE_TIER_CONFIRMED"}:
                    if item.key in settings:
                        raise ValueError("Duplicate Groq setting in .env")
                    settings[item.key] = item.value
            key = key or (settings.get("GROQ_API_KEY") or "").strip()
            if confirmed is None:
                confirmed = settings.get("GROQ_FREE_TIER_CONFIRMED")
    if not key:
        raise ValueError("Set GROQ_API_KEY in the owner-only workspace .env or environment")
    if confirmed != "1":
        raise ValueError("Confirm the key's organization is on Groq Free in the console, then set GROQ_FREE_TIER_CONFIRMED=1")
    return key


def quota_headers(headers) -> dict:
    fields = ("x-ratelimit-limit-requests", "x-ratelimit-remaining-requests", "x-ratelimit-limit-tokens",
              "x-ratelimit-remaining-tokens", "x-ratelimit-reset-requests", "x-ratelimit-reset-tokens")
    return {name: value for name in fields if (value := headers.get(name))
            and re.fullmatch(r"[0-9.hms]{1,35}", value)}


def retry_after(headers) -> float:
    value = headers.get("retry-after")
    if value is None:
        return 2.0
    try:
        seconds = float(value)
    except (ValueError, TypeError):
        try:
            date = parsedate_to_datetime(value)
            if date.tzinfo is None:
                return 2.0
            seconds = (date - datetime.now(UTC)).total_seconds()
        except (TypeError, ValueError, OverflowError):
            return 2.0
    return max(seconds, 0.25) if math.isfinite(seconds) else 2.0


def pace(rows: list[dict], *, clock=time, wait=sleep) -> None:
    """Leave quota headroom between tasks without consuming the task deadline."""
    now = clock()
    events = [request for row in rows for request in row["trace"]["requests"]
              if request.get("finished_unix", 0) > 0]
    cooldown = max((r["finished_unix"] + r.get("retry_after_seconds", 0) for r in events), default=now)
    if cooldown - now > 60:
        raise ValueError("Groq quota cooldown exceeds 60 seconds; resume the checkpoint after the rate limit resets")
    recent = sorted((r for r in events if r["finished_unix"] > now - 60), key=lambda r: r["finished_unix"])
    weights = [(r.get("input_tokens") or r["input_estimate"]) +
               max(r.get("output_tokens") or 0, r["output_limit"]) for r in recent]
    total = sum(weights)
    until = cooldown
    for index, (event, amount) in enumerate(zip(recent, weights)):
        if total <= 4800 and len(recent) - index <= 25:
            break
        total -= amount
        until = max(until, event["finished_unix"] + 60)
    if until > now:
        wait(until - now)
