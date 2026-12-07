import asyncio
import base64
import io

import aiohttp
from PIL import Image, ImageOps

MAX_IMAGE_DOWNLOAD_BYTES = 20 * 1024 * 1024  # 20 MB raw image before compression
MAX_INLINE_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB for non-image inline base64
MAX_TOTAL_INLINE_BYTES = 8 * 1024 * 1024  # 8 MB combined per Discord message
MAX_IMAGE_DIMENSION = 1568
JPEG_QUALITY = 85
CHUNK_SIZE = 64 * 1024


def _compress_and_encode(raw_bytes: bytes, mime_type: str) -> tuple[str, str, int]:
    final_bytes = raw_bytes
    final_mime = mime_type

    # Compress static images to JPEG; leave animated GIFs and non-images untouched
    if mime_type.startswith("image/") and mime_type != "image/gif":
        with Image.open(io.BytesIO(raw_bytes)) as img:
            transposed = ImageOps.exif_transpose(img)
            transposed.thumbnail(
                (MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION),
                Image.Resampling.LANCZOS,
            )
            if transposed.mode not in ("RGB", "L"):
                transposed = transposed.convert("RGB")

            buf = io.BytesIO()
            transposed.save(buf, format="JPEG", quality=JPEG_QUALITY, optimize=True)
            final_bytes = buf.getvalue()
            final_mime = "image/jpeg"

    final_size = len(final_bytes)
    if final_size > MAX_INLINE_FILE_SIZE_BYTES:
        raise ValueError(
            f"Encoded file size exceeds the {MAX_INLINE_FILE_SIZE_BYTES // (1024 * 1024)} MB limit"
        )

    encoded = base64.b64encode(final_bytes).decode("ascii")
    return encoded, final_mime, final_size


async def encode_file(
    aiohttp_session: aiohttp.ClientSession,
    attachment_url: str,
    mime_type: str,
) -> tuple[str, str, int]:
    is_image = mime_type.startswith("image/")
    download_limit = MAX_IMAGE_DOWNLOAD_BYTES if is_image else MAX_INLINE_FILE_SIZE_BYTES

    async with aiohttp_session.get(attachment_url) as response:
        response.raise_for_status()
        if response.content_length and response.content_length > download_limit:
            raise ValueError(
                f"File size exceeds the {download_limit // (1024 * 1024)} MB limit"
            )

        chunks = bytearray()
        async for chunk in response.content.iter_chunked(CHUNK_SIZE):
            chunks.extend(chunk)
            if len(chunks) > download_limit:
                raise ValueError(
                    f"File size exceeds the {download_limit // (1024 * 1024)} MB limit"
                )

    raw_bytes = bytes(chunks)
    del chunks

    return await asyncio.to_thread(_compress_and_encode, raw_bytes, mime_type)
