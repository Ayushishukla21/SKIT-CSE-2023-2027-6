"""Ethical & Lawful Scraping Guardrails for SmartCart AI.

Implements:
1. RobotsComplianceChecker: Consults robots.txt via urllib.robotparser before HTTP fetching.
2. RateLimiter: Per-domain crawl delay enforcement to avoid overloading target servers.
3. BotProtectionDetector: Safely detects HTTP 403/429 and CAPTCHA / anti-bot gates
   and aborts cleanly without ever attempting to bypass protections.
"""

from __future__ import annotations

import logging
import time
from typing import Callable, Dict, Optional
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

logger = logging.getLogger(__name__)


class BotProtectionDetectedError(RuntimeError):
    """Raised when a target responds with an anti-bot or CAPTCHA challenge."""


class RobotsComplianceChecker:
    """Checks target URLs against domain robots.txt rules."""

    def __init__(self, user_agent: str = "SmartCartAIBot/1.0") -> None:
        self.user_agent = user_agent
        self._parsers: Dict[str, RobotFileParser] = {}

    def load_rules_from_text(self, origin: str, robots_txt: str) -> None:
        """Load robots.txt rules directly from text (useful for testing/caching)."""
        parser = RobotFileParser()
        parser.set_url(f"{origin.rstrip('/')}/robots.txt")
        parser.parse(robots_txt.splitlines())
        self._parsers[origin.rstrip("/")] = parser

    def is_allowed(
        self,
        url: str,
        fetch_robots_fn: Optional[Callable[[str], Optional[str]]] = None,
        allow_when_unreachable: bool = False,
    ) -> bool:
        """Check whether `url` is permitted by the origin's robots.txt."""
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return False

        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._parsers:
            robots_url = f"{origin}/robots.txt"
            if fetch_robots_fn is not None:
                robots_body = fetch_robots_fn(robots_url)
                if robots_body is None:
                    return allow_when_unreachable
                self.load_rules_from_text(origin, robots_body)
            else:
                parser = RobotFileParser()
                parser.set_url(robots_url)
                try:
                    parser.read()
                    self._parsers[origin] = parser
                except Exception as exc:
                    logger.warning(f"Could not read robots.txt at {robots_url}: {exc}")
                    return allow_when_unreachable

        return self._parsers[origin].can_fetch(self.user_agent, url)


class RateLimiter:
    """Enforces a minimum delay between consecutive requests to the same domain."""

    def __init__(
        self,
        min_delay_seconds: float = 1.5,
        clock: Optional[Callable[[], float]] = None,
        sleeper: Optional[Callable[[float], None]] = None,
    ) -> None:
        if min_delay_seconds < 0:
            raise ValueError("min_delay_seconds cannot be negative")
        self.min_delay_seconds = float(min_delay_seconds)
        self._clock = clock or time.monotonic
        self._sleep = sleeper or time.sleep
        self._last_request_at: Dict[str, float] = {}

    def wait_if_needed(self, url: str) -> float:
        """Sleep remaining interval for domain if needed; return seconds waited."""
        domain = urlparse(url).netloc.lower() or "local"
        now = self._clock()
        waited = 0.0
        if domain in self._last_request_at and self.min_delay_seconds > 0:
            elapsed = now - self._last_request_at[domain]
            if elapsed < self.min_delay_seconds:
                waited = round(self.min_delay_seconds - elapsed, 4)
                self._sleep(waited)
        self._last_request_at[domain] = self._clock()
        return waited


class BotProtectionDetector:
    """Detects CAPTCHA, WAF, and rate-limit challenges so scraper halts safely."""

    CHALLENGE_STATUS_CODES = {403, 429, 503}
    CHALLENGE_MARKERS = (
        "captcha",
        "g-recaptcha",
        "hcaptcha",
        "cf-turnstile",
        "cloudflare",
        "verify you are human",
        "access denied",
        "attention required",
        "bot detection",
    )

    @classmethod
    def check_response(cls, status_code: int, html_text: str) -> Optional[str]:
        """Return reason string if response appears gated by anti-bot protection, else None."""
        lower_html = (html_text or "").lower()
        for marker in cls.CHALLENGE_MARKERS:
            if marker in lower_html:
                return f"Anti-bot / CAPTCHA marker detected ('{marker}')"
        if status_code in cls.CHALLENGE_STATUS_CODES:
            return f"HTTP {status_code} access/rate-limit block"
        return None
