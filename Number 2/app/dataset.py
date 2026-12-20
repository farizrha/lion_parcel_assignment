from __future__ import annotations

import csv
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core import (
    BLUR_THRESHOLD,
    analyze_image,
    describe_image,
    guess_mime_type,
    resolve_llm_config,
)

IMAGES_DIR = Path(os.getenv("IMAGES_DIR", "/app/images"))
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", "/app/output"))
OUTPUT_CSV = Path(os.getenv("OUTPUT_CSV", str(OUTPUT_DIR / "image_dataset.csv")))
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://localhost").rstrip("/")

CSV_COLUMNS = [
    "image_name",
    "image_url",
    "file_size_bytes",
    "width",
    "height",
    "blur_score",
    "blur_threshold",
    "is_blurred",
    "status",
    "result",
    "model",
    "duration_ms",
    "processed_at",
]


def _process_one(path: Path, model: str) -> dict[str, Any]:
    started = time.perf_counter()
    data = path.read_bytes()

    row: dict[str, Any] = {
        "image_name": path.name,
        "image_url": f"{PUBLIC_BASE_URL}/{path.name}",
        "file_size_bytes": len(data),
        "width": "",
        "height": "",
        "blur_score": "",
        "blur_threshold": BLUR_THRESHOLD,
        "is_blurred": "",
        "status": "",
        "result": "",
        "model": "",
        "duration_ms": "",
        "processed_at": datetime.now(timezone.utc).isoformat(),
    }

    try:
        stats = analyze_image(data)
        row["width"] = stats["width"]
        row["height"] = stats["height"]
        row["blur_score"] = round(float(stats["blur_score"]), 4)
        row["is_blurred"] = str(bool(stats["is_blurred"])).lower()

        if stats["is_blurred"]:
            row["status"] = "blur"
            row["result"] = "blur"
        else:
            mime_type = guess_mime_type(data)
            row["result"] = describe_image(data, mime_type)
            row["status"] = "described"
            row["model"] = model
    except Exception as exc:
        row["status"] = "error"
        row["result"] = f"ERROR: {exc}"

    row["duration_ms"] = round((time.perf_counter() - started) * 1000, 2)
    return row


def generate_dataset_csv() -> dict[str, Any]:
    """Scan IMAGES_DIR, process every image, write OUTPUT_CSV, return summary."""
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    model = resolve_llm_config()["model"]
    files = sorted(p for p in IMAGES_DIR.iterdir() if p.is_file())

    rows: list[dict[str, Any]] = []
    for path in files:
        row = _process_one(path, model)
        rows.append(row)
        print(f"{row['image_name']} -> {row['status']}: {str(row['result'])[:100]}")

    with OUTPUT_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    blurred = sum(1 for r in rows if r["status"] == "blur")
    described = sum(1 for r in rows if r["status"] == "described")
    errors = sum(1 for r in rows if r["status"] == "error")

    summary = {
        "csv_path": str(OUTPUT_CSV),
        "public_csv_url": f"{PUBLIC_BASE_URL}/output/{OUTPUT_CSV.name}",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_images": len(rows),
        "blurred": blurred,
        "described": described,
        "errors": errors,
        "model": model,
        "blur_threshold": BLUR_THRESHOLD,
        "columns": CSV_COLUMNS,
        "rows": rows,
    }
    return summary