# OWNER: Person A
"""Receipt thumbnails: grayscale, max 800 px long side, ~25 KB JPEG data URL.
The original upload is never written to disk; only this compressed form is kept."""
from __future__ import annotations

import base64
import io

from PIL import Image, ImageOps

MAX_SIDE = 800
TARGET_BYTES = 25 * 1024


def receipt_thumbnail(image_bytes: bytes) -> str:
    """Compress to a data URL, starting at quality 70 and stepping down to ~25 KB."""
    try:
        img = Image.open(io.BytesIO(image_bytes))
        img = ImageOps.exif_transpose(img)
        img = img.convert("L")  # grayscale: receipts need no colour
        if max(img.size) > MAX_SIDE:
            img.thumbnail((MAX_SIDE, MAX_SIDE))
        for quality in (70, 60, 50, 40, 30, 20):
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=quality, optimize=True)
            data = buf.getvalue()
            if len(data) <= TARGET_BYTES:
                break
    except Exception:
        return ""  # unrecognised image: no thumbnail, extraction still runs
    return f"data:image/jpeg;base64,{base64.b64encode(data).decode('ascii')}"
