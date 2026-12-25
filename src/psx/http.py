"""Shared HTTP helpers: a session with a browser-like User-Agent and retries.

PSX and Sarmaaya reject requests that do not look like a browser, and both can
be flaky, so every fetch goes through here.
"""
from __future__ import annotations

import time
import requests

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

DEFAULT_HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/json,*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Connection": "keep-alive",
}


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers.update(DEFAULT_HEADERS)
    return s


def get(session: requests.Session, url: str, *, timeout: int = 40,
        retries: int = 4, backoff: float = 2.0, **kwargs) -> requests.Response:
    """GET with retries and exponential backoff. Raises on final failure."""
    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            resp = session.get(url, timeout=timeout, **kwargs)
            resp.raise_for_status()
            return resp
        except Exception as exc:  # noqa: BLE001 - we retry everything
            last_exc = exc
            if attempt < retries:
                time.sleep(backoff * attempt)
    raise RuntimeError(f"GET failed after {retries} attempts: {url}: {last_exc}")
