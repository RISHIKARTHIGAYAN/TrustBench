# TrustBench API Contracts

## `GET /health`
Returns service status, application name, version, and environment.

## `POST /api/v1/quality/analyze`
- **Request**: `multipart/form-data` with `file` (PNG, JPEG, WEBP, BMP).
- **Responses**:
  - `200 OK`: `QualityAnalysisResponse` (`properties`, `blur`, `brightness`, `contrast`, `usability`, `thresholds_used`, `limitations`).
  - `400 Bad Request`: Empty or corrupt image.
  - `413 Payload Too Large`: Exceeds `MAX_UPLOAD_BYTES`.
  - `415 Unsupported Media Type`: Unsupported image format.
  - `422 Unprocessable Entity`: Exceeds dimension or pixel limits.

## `POST /api/v1/scenarios/preview`
- **Request**: `multipart/form-data` with `file`, `scenario_type` (`brightness`, `contrast`, `gaussian_blur`, `resolution_reduction`, `jpeg_compression`, `combined_degradation`), `params` (JSON string), `seed` (int, default `42`), `input_id` (optional string).
- **Responses**:
  - `200 OK`: `ScenarioPreviewResponse` (`scenario_id`, `input_id`, `scenario_type`, `seed`, `params`, `output_format`, `image_base64`).
  - `400 / 413 / 415 / 422`: Validation or parameter error (`ErrorResponse`: `{"error": "...", "detail": "..."}`).
