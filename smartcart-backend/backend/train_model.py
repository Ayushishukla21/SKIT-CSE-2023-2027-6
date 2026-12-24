"""
CLI script to train and evaluate the SmartCart AI price forecasting model
strictly from genuine non-demo observations in MySQL `price_history`.

Usage:
    python train_model.py
"""

from __future__ import annotations

import json
import sys

from dotenv import load_dotenv

load_dotenv()

from app.services.ml_forecaster import fetch_genuine_history, train_and_evaluate  # noqa: E402
from app.utils.errors import ApiError  # noqa: E402


def main() -> int:
    try:
        df = fetch_genuine_history()
        outcome = train_and_evaluate(df, save=True)
    except ApiError as err:
        print(f"Error [{err.code}]: {err.message}", file=sys.stderr)
        return 1

    printable = {k: v for k, v in outcome.items() if k != "predictor"}
    print(json.dumps(printable, indent=2))
    return 0 if outcome.get("validation_passed") else 2


if __name__ == "__main__":
    raise SystemExit(main())
