"""Pydantic schemas for image quality analysis."""

from pydantic import BaseModel


class ImagePropertiesSchema(BaseModel):
    width: int
    height: int
    aspect_ratio: float
    colour_mode: str
    file_format: str
    file_size_bytes: int
    resolution_category: str


class BlurAssessmentSchema(BaseModel):
    laplacian_variance: float
    blur_score: float
    is_blurry: bool


class BrightnessAssessmentSchema(BaseModel):
    mean_brightness: float
    brightness_std: float
    underexposed: bool
    overexposed: bool
    dark_pixel_ratio: float
    bright_pixel_ratio: float


class IntensityPercentilesSchema(BaseModel):
    p5: float
    p50: float
    p95: float


class ContrastAssessmentSchema(BaseModel):
    grayscale_contrast: float
    dynamic_range: float
    intensity_percentiles: IntensityPercentilesSchema
    low_contrast: bool


class UsabilityAssessmentSchema(BaseModel):
    resolution_suitable: bool
    blur_warning: bool
    brightness_warning: bool
    contrast_warning: bool
    warnings: list[str]
    overall_score: float
    quality_category: str
    explanation: str


class QualityAnalysisResponse(BaseModel):
    properties: ImagePropertiesSchema
    blur: BlurAssessmentSchema
    brightness: BrightnessAssessmentSchema
    contrast: ContrastAssessmentSchema
    usability: UsabilityAssessmentSchema
    thresholds_used: dict[str, float | int]
    limitations: str
