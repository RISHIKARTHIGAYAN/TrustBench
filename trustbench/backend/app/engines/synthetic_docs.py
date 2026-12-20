"""Deterministic synthetic KYC-style document generator.

Generates clearly labeled fictional test documents for OCR robustness
benchmarking. Contains NO real government layouts, logos, or PII.
"""

from dataclasses import asdict, dataclass
import json
from pathlib import Path
import random
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

_FIRST_NAMES = ["Aarav", "Maya", "Rohan", "Neha", "Kiran", "Sana", "Vikram", "Ananya"]
_LAST_NAMES = ["Sharma", "Patel", "Nair", "Mehta", "Verma", "Rao", "Iyer", "Kapoor"]
_CITIES = ["Bengaluru", "Pune", "Hyderabad", "Chennai", "Mumbai", "Jaipur"]
_CATEGORIES = ["SYNTH_ID_CARD", "SYNTH_ADDRESS_PROOF", "SYNTH_FINTECH_KYC"]


@dataclass(frozen=True)
class SyntheticDocumentSample:
    """Single synthetic document image and its separate ground-truth annotation."""

    sample_id: str
    image_bgr: np.ndarray
    fields: dict[str, str]
    ground_truth_text: str


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for font_name in ("arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(font_name, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def generate_synthetic_document(sample_index: int, seed: int = 42) -> SyntheticDocumentSample:
    """Generate a single deterministic synthetic KYC-style document image."""
    rng = random.Random(seed + sample_index * 1009)
    full_name = f"{rng.choice(_FIRST_NAMES)} {rng.choice(_LAST_NAMES)}"
    ref_num = f"SYN-{rng.randint(100000, 999999)}-{rng.randint(10, 99)}"
    dob = f"{rng.randint(1975, 2002):04d}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
    city = rng.choice(_CITIES)
    address = f"{rng.randint(10, 999)} Sample Street, {city}"
    expiry = f"{rng.randint(2028, 2035):04d}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
    category = rng.choice(_CATEGORIES)

    fields = {
        "full_name": full_name,
        "reference_number": ref_num,
        "date_of_birth": dob,
        "address": address,
        "expiry_date": expiry,
        "document_category": category,
    }

    lines = [
        "SYNTHETIC TEST DOCUMENT",
        f"Category: {category}",
        f"Name: {full_name}",
        f"Ref No: {ref_num}",
        f"DOB: {dob}",
        f"Address: {address}",
        f"Expiry: {expiry}",
    ]
    ground_truth_text = "\n".join(lines)

    # Render clean high-contrast document card
    width, height = 900, 540
    img = Image.new("RGB", (width, height), color=(248, 249, 252))
    draw = ImageDraw.Draw(img)

    # Header bar & border
    draw.rectangle([(16, 16), (width - 16, height - 16)], outline=(40, 60, 100), width=4)
    draw.rectangle([(16, 16), (width - 16, 86)], fill=(35, 55, 95))

    header_font = _load_font(28)
    body_font = _load_font(24)

    draw.text((36, 34), lines[0], fill=(255, 255, 255), font=header_font)

    # Synthetic placeholder box instead of any real photo
    draw.rectangle([(width - 210, 120), (width - 45, 310)], outline=(120, 130, 150), width=2, fill=(230, 234, 240))
    draw.text((width - 185, 200), "SYNTHETIC\nPLACEHOLDER", fill=(90, 100, 120), font=_load_font(18))

    y = 120
    for line in lines[1:]:
        draw.text((36, y), line, fill=(20, 25, 35), font=body_font)
        y += 58

    image_bgr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    return SyntheticDocumentSample(
        sample_id=f"synth_{seed}_{sample_index:03d}",
        image_bgr=image_bgr,
        fields=fields,
        ground_truth_text=ground_truth_text,
    )


def generate_synthetic_dataset(
    count: int = 5,
    seed: int = 42,
    output_dir: Path | None = None,
) -> list[SyntheticDocumentSample]:
    """Generate a deterministic batch of synthetic documents, optionally saving to disk."""
    samples = [generate_synthetic_document(i, seed=seed) for i in range(count)]
    if output_dir is not None:
        images_dir = output_dir / "images"
        images_dir.mkdir(parents=True, exist_ok=True)
        annotations: list[dict[str, Any]] = []
        for s in samples:
            img_path = images_dir / f"{s.sample_id}.png"
            cv2.imwrite(str(img_path), s.image_bgr)
            annotations.append(
                {
                    "sample_id": s.sample_id,
                    "image_file": f"images/{s.sample_id}.png",
                    "fields": s.fields,
                    "ground_truth_text": s.ground_truth_text,
                }
            )
        gt_path = output_dir / "ground_truth.json"
        gt_path.write_text(json.dumps({"seed": seed, "count": count, "samples": annotations}, indent=2), encoding="utf-8")
    return samples
