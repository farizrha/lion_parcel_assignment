#!/usr/bin/env python3
from __future__ import annotations

import json

from app.dataset import generate_dataset_csv


def main() -> None:
    summary = generate_dataset_csv()
    printable = {k: v for k, v in summary.items() if k != "rows"}
    print("\nSummary:")
    print(json.dumps(printable, indent=2))
    print(f"\nCSV written to {summary['csv_path']}")


if __name__ == "__main__":
    main()