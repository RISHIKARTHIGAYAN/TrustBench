"""Shared pytest fixtures and synthetic image generators."""

import io
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.api.auth_routes import _AUTH_RATE_BUCKETS
from app.main import app


@pytest.fixture
def client() -> TestClient:
    _AUTH_RATE_BUCKETS.clear()
    return TestClient(app)


def make_sharp_synthetic_bgr(width: int = 640, height: int = 480) -> np.ndarray:
    """Create a sharp, high-contrast synthetic checkerboard/grid image."""
    img = np.full((height, width, 3), 220, dtype=np.uint8)
    for y in range(0, height, 32):
        for x in range(0, width, 32):
            if ((x // 32) + (y // 32)) % 2 == 0:
                img[y : y + 32, x : x + 32] = (30, 30, 30)
    cv2.rectangle(img, (40, 40), (width - 40, height - 40), (0, 120, 220), 4)
    return img


def encode_bgr_to_png_bytes(image_bgr: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", image_bgr)
    assert ok
    return buf.tobytes()


def encode_rgb_to_format_bytes(width: int, height: int, fmt: str, color: tuple[int, int, int] = (128, 128, 128)) -> bytes:
    pil_img = Image.new("RGB", (width, height), color=color)
    buf = io.BytesIO()
    pil_img.save(buf, format=fmt)
    return buf.getvalue()


@pytest.fixture
def sharp_image_bgr() -> np.ndarray:
    return make_sharp_synthetic_bgr()


@pytest.fixture
def sharp_png_bytes(sharp_image_bgr: np.ndarray) -> bytes:
    return encode_bgr_to_png_bytes(sharp_image_bgr)
