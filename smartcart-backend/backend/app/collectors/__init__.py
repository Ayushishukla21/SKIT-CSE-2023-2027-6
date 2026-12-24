"""Permitted data collection adapters for SmartCart AI."""

from app.collectors.base import CollectionBatch, PlatformCollector, normalize_raw_item
from app.collectors.platforms import (
    BlinkitCollector,
    FlipkartMinutesCollector,
    InstamartCollector,
    ZeptoCollector,
    build_default_collectors,
)

__all__ = [
    "BlinkitCollector",
    "CollectionBatch",
    "FlipkartMinutesCollector",
    "InstamartCollector",
    "PlatformCollector",
    "ZeptoCollector",
    "build_default_collectors",
    "normalize_raw_item",
]
