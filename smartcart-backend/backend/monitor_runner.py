"""
CLI runner for automated price monitoring and status inspection.

Examples:
    python monitor_runner.py --once
    python monitor_runner.py --once --pincode 302017 --platform-id 1
    python monitor_runner.py --interval-minutes 30 --pincode 302017
    python monitor_runner.py --status
"""

from __future__ import annotations

import argparse
import json
import signal
import sys
import time

from dotenv import load_dotenv

load_dotenv()

from app.services import collector_service  # noqa: E402
from app.services.monitoring_scheduler import MonitoringScheduler  # noqa: E402
from app.utils.errors import ApiError  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="SmartCart AI price monitoring runner")
    parser.add_argument("--once", action="store_true", help="Run a single collection cycle and exit")
    parser.add_argument("--status", action="store_true", help="Print platform collection status and exit")
    parser.add_argument("--platform-id", type=int, default=None, help="Collect only one platform (1-4)")
    parser.add_argument("--pincode", type=str, default=None, help="6-digit location PIN code")
    parser.add_argument("--interval-minutes", type=float, default=30.0, help="Loop interval in minutes")
    args = parser.parse_args(argv)

    try:
        if args.status:
            print(json.dumps(collector_service.get_monitoring_status(), indent=2))
            return 0

        if args.once:
            summary = collector_service.run_collection(platform_id=args.platform_id, pincode=args.pincode)
            print(json.dumps(summary, indent=2))
            return 0

        interval_seconds = max(1, int(args.interval_minutes * 60))
        sched = MonitoringScheduler()
        stop_requested = False

        def _handle_sig(_signum, _frame):
            nonlocal stop_requested
            stop_requested = True
            sched.stop()

        signal.signal(signal.SIGINT, _handle_sig)
        signal.signal(signal.SIGTERM, _handle_sig)

        sched.start(interval_seconds=interval_seconds, pincode=args.pincode, run_immediately=True)
        print(f"Monitoring scheduler started (interval={interval_seconds}s, pincode={args.pincode})")
        while not stop_requested and sched.is_running():
            time.sleep(1)
        return 0
    except ApiError as err:
        print(f"Error [{err.code}]: {err.message}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
