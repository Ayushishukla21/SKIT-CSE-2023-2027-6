"""Platform-specific collector definitions matching fixed platform IDs 1..4."""

from __future__ import annotations

from typing import Dict

from app.collectors.base import PlatformCollector


class BlinkitCollector(PlatformCollector):
    platform_id = 1
    platform_name = "Blinkit"
    env_prefix = "BLINKIT"
    supports_pincode = True


class ZeptoCollector(PlatformCollector):
    platform_id = 2
    platform_name = "Zepto"
    env_prefix = "ZEPTO"
    supports_pincode = True


class InstamartCollector(PlatformCollector):
    platform_id = 3
    platform_name = "Instamart"
    env_prefix = "INSTAMART"
    supports_pincode = True


class FlipkartMinutesCollector(PlatformCollector):
    platform_id = 4
    platform_name = "Flipkart Minutes"
    env_prefix = "FLIPKART_MINUTES"
    supports_pincode = True


def build_default_collectors() -> Dict[int, PlatformCollector]:
    collectors = [
        BlinkitCollector(),
        ZeptoCollector(),
        InstamartCollector(),
        FlipkartMinutesCollector(),
    ]
    return {c.platform_id: c for c in collectors}
