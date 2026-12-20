from __future__ import annotations

from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from openai import APIError, AuthenticationError, RateLimitError
from pydantic import BaseModel

from app.core import (
    describe_image,
    fetch_image_bytes,
    is_blurred,
    resolve_llm_config,
)
from app.dataset import OUTPUT_CSV, OUTPUT_DIR, generate_dataset_csv

IMAGES_DIR = Path("/app/images")
IMAGES_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Blur Detection and OpenAI Image Description API")


class ImageUrlRequest(BaseModel):
    image_url: str


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "llm": resolve_llm_config()}


@app.post("/describe")
async def describe_endpoint(payload: ImageUrlRequest) -> dict:
    image_url = (payload.image_url or "").strip()
    if not image_url:
        raise HTTPException(status_code=400, detail="image_url is required")

    try:
        image_bytes, mime_type = await fetch_image_bytes(image_url)
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to fetch image ({exc.response.status_code}): {image_url}",
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to fetch image: {exc}") from exc

    try:
        blurred = await run_in_threadpool(is_blurred, image_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if blurred:
        return {"result": "blur"}

    try:
        description = await run_in_threadpool(describe_image, image_bytes, mime_type)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except AuthenticationError as exc:
        raise HTTPException(status_code=502, detail=f"LLM authentication failed: {exc}") from exc
    except RateLimitError as exc:
        raise HTTPException(status_code=502, detail=f"LLM rate/quota error: {exc}") from exc
    except APIError as exc:
        raise HTTPException(status_code=502, detail=f"LLM API error: {exc}") from exc

    return {"result": description}


@app.post("/generate-csv")
async def generate_csv_endpoint() -> dict:
    """Scan /app/images, run blur detection + description, write /app/output/image_dataset.csv."""
    summary = await run_in_threadpool(generate_dataset_csv)
    return summary


@app.get("/dataset")
def dataset_json() -> dict:
    """Return the last generated CSV as JSON rows (re-generates if missing)."""
    if not OUTPUT_CSV.exists():
        return generate_dataset_csv()
    import csv as _csv

    with OUTPUT_CSV.open(newline="", encoding="utf-8") as f:
        rows = list(_csv.DictReader(f))
    return {
        "csv_path": str(OUTPUT_CSV),
        "total_images": len(rows),
        "rows": rows,
    }


@app.get("/dataset.csv")
def dataset_download():
    if not OUTPUT_CSV.exists():
        generate_dataset_csv()
    return FileResponse(
        path=str(OUTPUT_CSV),
        media_type="text/csv",
        filename=OUTPUT_CSV.name,
    )


# Serve generated output at /output/<filename>
app.mount("/output", StaticFiles(directory=str(OUTPUT_DIR)), name="output")

# Serve images at root so http://localhost/<filename> works as in the assessment example
app.mount("/", StaticFiles(directory=str(IMAGES_DIR)), name="images")