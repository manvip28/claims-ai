"""Centralized Gemini 4 model registry and client initialization.

Strict Build with Gemini 4 Hackathon guardrails:
- Do NOT pass custom temperature, top_p, top_k, or legacy thinking_budget.
- Do NOT pass thinking_level="minimal" to Neon or Hydrogen.
- Do NOT call manual context-caching endpoints (95% implicit caching runs automatically >= 4,096 tokens).
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from dotenv import load_dotenv
from google import genai
from google.genai import types

T = TypeVar("T")

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

# Verified model identifiers from the Build with Gemini 4 Hackathon Builder Guide
MODEL_IDS: dict[str, str] = {
    "frontier_deep": "gemini-4-carbon",
    "frontier_fast": "gemini-4-neon",
    "fast_workhorse": "gemini-4-hydrogen",
    "text_fast_lite": "gemini-3.5-flash-lite",
    "decisions": "gemini-decision-1",
    "tts_fast": "gemini-3.8-flash-lite-tts",
}

VALID_THINKING_LEVELS = ("low", "medium", "high", "xhigh")

# IRDAI 2024 Health Insurance Master Circular SLA limits (in minutes)
IRDAI_SLA_MINUTES: dict[str, int] = {
    "pre_auth": 60,         # 1-hour cashless pre-authorization mandate
    "enhancement": 60,      # 1-hour interim enhancement turnaround
    "query_loop": 60,       # 1-hour re-assessment upon hospital query response
    "final_discharge": 180, # 3-hour final cashless discharge mandate
}


def get_api_key() -> str:
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. Add your Google AI Studio key to E:\\insurance-ai\\.env"
        )
    return api_key


def get_stable_client() -> genai.Client:
    """Stable v1 client with bounded timeout and single SDK attempt so app-level fallback is instant."""
    return genai.Client(
        api_key=get_api_key(),
        http_options=types.HttpOptions(
            timeout=45_000,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )


def get_beta_client() -> genai.Client:
    """v1beta client required for the Gemini Decisions API (gemini-decision-1)."""
    return genai.Client(api_key=get_api_key(), http_options={"api_version": "v1beta"})


def is_fallback_worthy_error(exc: Exception) -> bool:
    msg = str(exc).upper()
    return any(
        tok in msg
        for tok in (
            "503",
            "429",
            "UNAVAILABLE",
            "RESOURCE_EXHAUSTED",
            "LIMIT: 0",
            "DEADLINE_EXCEEDED",
            "TIMED OUT",
            "TIMEOUT",
        )
    )


def call_with_retry(
    fn: Callable[[], T],
    max_attempts: int = 3,
    base_delay_s: float = 1.5,
) -> T:
    """Retry transient Gemini API 503/429 spikes with exponential backoff.
    Fails fast on Free-Tier `limit: 0` quota errors so callers can fall back immediately.
    """
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            msg = str(exc).upper()
            if "LIMIT: 0" in msg:
                raise
            is_transient = any(
                code in msg
                for code in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED")
            )
            if not is_transient or attempt == max_attempts:
                raise
            time.sleep(base_delay_s * (2 ** (attempt - 1)))
    assert last_exc is not None
    raise last_exc
