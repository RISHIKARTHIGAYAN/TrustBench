"""Common API schemas."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    environment: str


class ErrorResponse(BaseModel):
    error: str
    detail: str
