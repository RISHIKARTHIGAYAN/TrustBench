"""Safe image decoding and validation utilities."""

from dataclasses import dataclass
import io

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError


SUPPORTED_FORMATS = {"PNG", "JPEG", "WEBP", "BMP"}


class ImageValidationError(Exception):
    """Raised when an uploaded image fails validation or decoding."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class DecodedImage:
    """Validated and decoded image payload."""

    image_bgr: np.ndarray
    colour_mode: str
    file_format: str
    file_size_bytes: int


def decode_and_validate_image(
    raw_bytes: bytes,
    *,
    max_upload_bytes: int,
    max_width: int,
    max_height: int,
    max_pixels: int,
) -> DecodedImage:
    """Validate file size, format, dimensions, and decode to OpenCV BGR array."""
    file_size = len(raw_bytes)
    if file_size == 0:
        raise ImageValidationError("Uploaded file is empty.", status_code=400)
    if file_size > max_upload_bytes:
        raise ImageValidationError(
            f"File size ({file_size} bytes) exceeds maximum allowed ({max_upload_bytes} bytes).",
            status_code=413,
        )

    # Guard against decompression bombs in Pillow
    previous_max_pixels = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = max_pixels
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            file_format = (img.format or "UNKNOWN").upper()
            if file_format not in SUPPORTED_FORMATS:
                raise ImageValidationError(
                    f"Unsupported image format '{file_format}'. Supported: {sorted(SUPPORTED_FORMATS)}.",
                    status_code=415,
                )
            width, height = img.size
            if width <= 0 or height <= 0:
                raise ImageValidationError("Invalid image dimensions.", status_code=400)
            if width > max_width or height > max_height:
                raise ImageValidationError(
                    f"Image dimensions ({width}x{height}) exceed maximum allowed ({max_width}x{max_height}).",
                    status_code=422,
                )
            if width * height > max_pixels:
                raise ImageValidationError(
                    f"Image pixel count ({width * height}) exceeds maximum allowed ({max_pixels}).",
                    status_code=422,
                )
            colour_mode = img.mode
            img.verify()
    except Image.DecompressionBombError as exc:
        raise ImageValidationError("Image exceeds safe decompression pixel limits.", status_code=422) from exc
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise ImageValidationError("Invalid or corrupted image file.", status_code=400) from exc
    finally:
        Image.MAX_IMAGE_PIXELS = previous_max_pixels

    arr = np.frombuffer(raw_bytes, dtype=np.uint8)
    image_bgr = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
    if image_bgr is None or image_bgr.size == 0:
        raise ImageValidationError("Failed to decode image bytes.", status_code=400)

    return DecodedImage(
        image_bgr=image_bgr,
        colour_mode=colour_mode,
        file_format=file_format,
        file_size_bytes=file_size,
    )
