from __future__ import annotations

import base64
import io
import os
from functools import lru_cache

import cv2
import httpx
import numpy as np
from openai import OpenAI
from PIL import Image

BLUR_THRESHOLD = float(os.getenv("BLUR_THRESHOLD", "100.0"))
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "").strip()
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "").strip()

HELIPOD_BASE_URL = "https://ai.helipod.io/v1"
HELIPOD_DEFAULT_MODEL = "gpt-6-luna"
OPENAI_DEFAULT_MODEL = "gpt-4o-mini"

_MIME_MAP = {
    "jpeg": "image/jpeg",
    "jpg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
    "gif": "image/gif",
    "bmp": "image/bmp",
}


def guess_mime_type(image_bytes: bytes, fallback: str = "image/jpeg") -> str:
    try:
        with Image.open(io.BytesIO(image_bytes)) as im:
            fmt = (im.format or "").lower()
        return _MIME_MAP.get(fmt, fallback)
    except Exception:
        return fallback


def decode_image(image_bytes: bytes) -> np.ndarray:
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Invalid image data")
    return img


def laplacian_variance(image_bytes: bytes) -> float:
    img = decode_image(image_bytes)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def analyze_image(image_bytes: bytes) -> dict[str, float | int | bool]:
    """Decode once and return dimensions + blur score + blurred flag."""
    img = decode_image(image_bytes)
    height, width = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    return {
        "width": int(width),
        "height": int(height),
        "blur_score": score,
        "is_blurred": score < BLUR_THRESHOLD,
    }


def is_blurred(image_bytes: bytes, threshold: float | None = None) -> bool:
    if threshold is None:
        return bool(analyze_image(image_bytes)["is_blurred"])
    return laplacian_variance(image_bytes) < threshold


def _is_helipod_key(api_key: str) -> bool:
    return api_key.startswith("hel_")


def _resolve_base_url(api_key: str) -> str:
    if OPENAI_BASE_URL:
        return OPENAI_BASE_URL.rstrip("/")
    if _is_helipod_key(api_key):
        return HELIPOD_BASE_URL
    return ""


def _resolve_model(api_key: str) -> str:
    if OPENAI_MODEL:
        return OPENAI_MODEL
    if _is_helipod_key(api_key):
        return HELIPOD_DEFAULT_MODEL
    return OPENAI_DEFAULT_MODEL


def resolve_llm_config() -> dict:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    base_url = _resolve_base_url(api_key) if api_key else ""
    model = _resolve_model(api_key) if api_key else (OPENAI_MODEL or OPENAI_DEFAULT_MODEL)
    return {
        "api_key_set": bool(api_key),
        "key_prefix": api_key[:7] if api_key else "",
        "base_url": base_url or "https://api.openai.com/v1 (OpenAI default)",
        "model": model,
    }


@lru_cache(maxsize=1)
def get_openai_client() -> OpenAI:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY environment variable is not set")
    base_url = _resolve_base_url(api_key)
    kwargs = {"api_key": api_key}
    if base_url:
        kwargs["base_url"] = base_url
    return OpenAI(**kwargs)


def describe_image(image_bytes: bytes, mime_type: str) -> str:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    model = _resolve_model(api_key)

    b64 = base64.b64encode(image_bytes).decode("ascii")
    data_url = f"data:{mime_type};base64,{b64}"

    client = get_openai_client()
    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "Describe the content of this image in one concise sentence.",
                    },
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ],
        max_tokens=120,
    )
    return (response.choices[0].message.content or "").strip()


async def fetch_image_bytes(image_url: str) -> tuple[bytes, str]:
    async with httpx.AsyncClient(follow_redirects=True, timeout=15.0) as client:
        response = await client.get(image_url)
        response.raise_for_status()
        image_bytes = response.content
        mime_type = (
            response.headers.get("content-type", "").split(";")[0].strip().lower()
        )
    if not mime_type.startswith("image/"):
        mime_type = guess_mime_type(image_bytes)
    return image_bytes, mime_type