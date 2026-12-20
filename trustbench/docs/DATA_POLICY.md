# TrustBench Data Policy

## Approved Data Sources

- Programmatically generated synthetic images (used in automated tests).
- Appropriately licensed public research datasets (when explicitly documented).

## Prohibited Data

- **Never** use real Aadhaar, PAN, passport, driver's license, or customer biometric images.
- **Never** use unauthorised production KYC data.
- **Never** commit generated datasets or uploaded images to version control.

## Privacy & Retention

- Uploaded images are processed **in memory only** and are not persisted to disk by default.
- Structured logs record only metadata (format, byte size, quality category, scenario ID) and never log image bytes or PII.
