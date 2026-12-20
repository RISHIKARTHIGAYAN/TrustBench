"""Regression tests for SQLite persistence layer (Priority 1)."""
import json
import hashlib
import tempfile
from pathlib import Path

from app.core.db import ExperimentStore