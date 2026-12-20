"""Configurable, Unicode-aware text normalization for OCR evaluation."""

from dataclasses import asdict, dataclass
import re
import unicodedata


@dataclass(frozen=True)
class NormalizationPolicy:
    """Configurable text normalization policy."""

    unicode_form: str = "NFKC"
    collapse_whitespace: bool = True
    lowercase: bool = False
    strip_punctuation: bool = False

    def to_dict(self) -> dict[str, str | bool]:
        return asdict(self)


DEFAULT_POLICY = NormalizationPolicy()
CASE_INSENSITIVE_POLICY = NormalizationPolicy(lowercase=True)


def normalize_with_policy(text: str | None, policy: NormalizationPolicy = DEFAULT_POLICY) -> str:
    """Normalize text according to the given policy while preserving meaningful characters."""
    if not text:
        return ""
    result = unicodedata.normalize(policy.unicode_form, text) if policy.unicode_form else text
    if policy.collapse_whitespace:
        result = re.sub(r"\s+", " ", result).strip()
    else:
        result = result.strip()
    if policy.lowercase:
        result = result.lower()
    if policy.strip_punctuation:
        result = re.sub(r"[^\w\s]", "", result)
        if policy.collapse_whitespace:
            result = re.sub(r"\s+", " ", result).strip()
    return result


def get_field_policy(field_name: str) -> NormalizationPolicy:
    """Return field-specific normalization policy.

    Identity numbers and dates preserve punctuation/delimiters; names and addresses
    allow case-insensitive comparison.
    """
    if field_name in {"reference_number", "date_of_birth", "expiry_date"}:
        return NormalizationPolicy(unicode_form="NFKC", collapse_whitespace=True, lowercase=False)
    return NormalizationPolicy(unicode_form="NFKC", collapse_whitespace=True, lowercase=True)
