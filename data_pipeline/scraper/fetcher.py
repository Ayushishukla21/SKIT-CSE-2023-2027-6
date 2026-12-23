"""HTTP & HTML Snapshot Fetcher with Compliance Guardrails for SmartCart AI."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path
from typing import Optional
import requests

from data_pipeline.scraper.compliance import (
    BotProtectionDetector,
    RateLimiter,
    RobotsComplianceChecker,
)

logger = logging.getLogger(__name__)


@dataclass
class FetchResult:
    """Result container for fetching an HTML page or local snapshot."""

    source_url: str
    status: str  # OK | DISALLOWED_BY_ROBOTS | BLOCKED_BY_BOT_PROTECTION | NETWORK_ERROR | FILE_NOT_FOUND
    http_status: Optional[int]
    html: str
    error: Optional[str] = None
    mode: str = "live"


class PoliteHttpFetcher:
    """Polite, compliant HTTP fetcher and local HTML snapshot reader."""

    DEFAULT_HEADERS = {
        "User-Agent": "SmartCartAIBot/1.0 (Academic Research Prototype; +https://github.com/Ayushishukla21/SKIT-CSE-2023-2027-6)",
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-IN,en;q=0.9",
    }

    def __init__(
        self,
        session: Optional[requests.Session] = None,
        robots_checker: Optional[RobotsComplianceChecker] = None,
        rate_limiter: Optional[RateLimiter] = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        self.session = session or requests.Session()
        self.session.headers.update(self.DEFAULT_HEADERS)
        self.robots_checker = robots_checker or RobotsComplianceChecker(
            user_agent=self.DEFAULT_HEADERS["User-Agent"]
        )
        self.rate_limiter = rate_limiter or RateLimiter(min_delay_seconds=1.5)
        self.timeout_seconds = timeout_seconds

    def fetch_url(
        self,
        url: str,
        respect_robots: bool = True,
        allow_when_robots_unreachable: bool = False,
    ) -> FetchResult:
        """Fetch an authorized URL respecting robots.txt, crawl delay, and bot gates."""
        if respect_robots:
            def _fetch_robots(robots_url: str) -> Optional[str]:
                try:
                    resp = self.session.get(robots_url, timeout=self.timeout_seconds)
                    return resp.text if resp.status_code == 200 else None
                except Exception:
                    return None

            allowed = self.robots_checker.is_allowed(
                url,
                fetch_robots_fn=_fetch_robots,
                allow_when_unreachable=allow_when_robots_unreachable,
            )
            if not allowed:
                return FetchResult(
                    source_url=url,
                    status="DISALLOWED_BY_ROBOTS",
                    http_status=None,
                    html="",
                    error=f"Blocked by robots.txt policy for {url}",
                    mode="live",
                )

        self.rate_limiter.wait_if_needed(url)

        try:
            response = self.session.get(url, timeout=self.timeout_seconds)
        except Exception as exc:
            return FetchResult(
                source_url=url,
                status="NETWORK_ERROR",
                http_status=None,
                html="",
                error=str(exc),
                mode="live",
            )

        block_reason = BotProtectionDetector.check_response(response.status_code, response.text)
        if block_reason:
            logger.warning(f"Aborting scrape of {url}: {block_reason}")
            return FetchResult(
                source_url=url,
                status="BLOCKED_BY_BOT_PROTECTION",
                http_status=response.status_code,
                html="",
                error=block_reason,
                mode="live",
            )

        if response.status_code >= 400:
            return FetchResult(
                source_url=url,
                status="NETWORK_ERROR",
                http_status=response.status_code,
                html="",
                error=f"HTTP error status {response.status_code}",
                mode="live",
            )

        return FetchResult(
            source_url=url,
            status="OK",
            http_status=response.status_code,
            html=response.text,
            mode="live",
        )

    def fetch_snapshot(self, html_path: Path) -> FetchResult:
        """Read a captured HTML storefront snapshot from disk."""
        path = Path(html_path)
        if not path.exists():
            return FetchResult(
                source_url=str(path),
                status="FILE_NOT_FOUND",
                http_status=None,
                html="",
                error=f"HTML snapshot not found: {path}",
                mode="snapshot",
            )

        html = path.read_text(encoding="utf-8")
        return FetchResult(
            source_url=path.as_uri(),
            status="OK",
            http_status=200,
            html=html,
            mode="snapshot",
        )
