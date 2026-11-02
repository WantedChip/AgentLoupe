"""Redaction detection and masking rules covering the 5 core PII categories."""

from __future__ import annotations

import re
from typing import Mapping, Sequence

# The 5 locked PII categories
CATEGORIES: tuple[str, ...] = (
    "email",
    "phone",
    "credit_card",
    "api_key",
    "ip_address",
)

# High-speed compiled regex patterns
EMAIL_PATTERN: re.Pattern[str] = re.compile(
    r"\b[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+\b"
)

# North American & international formats: +1 (555) 123-4567, 555-123-4567, 555.123.4567 x123, etc.
PHONE_PATTERN: re.Pattern[str] = re.compile(
    r"(?:\b|(?=[+(]))(?:\+?\d{1,3}[-. ]+)?(?:\(\d{2,4}\)|\b\d{2,4})[-. ]*\d{3,4}[-. ]*\d{3,4}(?:\s*(?:x|ext\.?)\s*\d+)?\b"
)

# 13-19 digit card formats (Visa, MasterCard, Amex, Discover with spaces/dashes)
CREDIT_CARD_PATTERN: re.Pattern[str] = re.compile(
    r"\b(?:\d{4}[- ]){3}\d{1,4}\b|\b(?:\d{4}[- ]\d{6}[- ]\d{5})\b|\b(?:4[0-9]{12}(?:[0-9]{3})?|5[1-5][0-9]{14}|3[47][0-9]{13}|6(?:011|5[0-9]{2})[0-9]{12})\b"
)

# API tokens: OpenAI keys, Bearer tokens, GitHub tokens, AWS keys, generic secret tokens
API_KEY_PATTERN: re.Pattern[str] = re.compile(
    r"\b(?:Bearer\s+[A-Za-z0-9_\-\.]{20,}|sk-[A-Za-z0-9_\-]{20,}|gh[pousr]_[A-Za-z0-9]{36,}|AKIA[0-9A-Z]{16}|key-[a-zA-Z0-9_\-]{16,}|secret_[a-zA-Z0-9_\-]{16,})\b"
)

# IPv4 addresses
IP_ADDRESS_PATTERN: re.Pattern[str] = re.compile(
    r"\b(?:\d{1,3}\.){3}\d{1,3}\b"
)

RULES_MAP: dict[str, re.Pattern[str]] = {
    "api_key": API_KEY_PATTERN,
    "credit_card": CREDIT_CARD_PATTERN,
    "email": EMAIL_PATTERN,
    "phone": PHONE_PATTERN,
    "ip_address": IP_ADDRESS_PATTERN,
}


def format_redacted_token(category: str) -> str:
    """Format the irreversible placeholder token for a redacted category."""
    return f"[REDACTED:{category}]"


def detect_email(text: str) -> list[str]:
    """Detect email address occurrences in text."""
    if not text:
        return []
    return [m.group(0) for m in EMAIL_PATTERN.finditer(text)]


def detect_phone(text: str) -> list[str]:
    """Detect phone number occurrences in text."""
    if not text:
        return []
    return [m.group(0) for m in PHONE_PATTERN.finditer(text)]


def detect_credit_card(text: str) -> list[str]:
    """Detect credit card number occurrences in text."""
    if not text:
        return []
    return [m.group(0) for m in CREDIT_CARD_PATTERN.finditer(text)]


def detect_api_key(text: str) -> list[str]:
    """Detect API key and secret token occurrences in text."""
    if not text:
        return []
    return [m.group(0) for m in API_KEY_PATTERN.finditer(text)]


def detect_ip_address(text: str) -> list[str]:
    """Detect IPv4 address occurrences in text."""
    if not text:
        return []
    return [m.group(0) for m in IP_ADDRESS_PATTERN.finditer(text)]


def _normalize_categories(
    categories: Sequence[str] | Mapping[str, bool] | None,
) -> set[str]:
    """Resolve active category set from sequence, mapping, or None default."""
    if categories is None:
        return set(CATEGORIES)
    if isinstance(categories, Mapping):
        return {k for k, v in categories.items() if v and k in RULES_MAP}
    return {c for c in categories if c in RULES_MAP}


def detect_pii(
    text: str,
    categories: Sequence[str] | Mapping[str, bool] | None = None,
) -> dict[str, list[str]]:
    """Detect all PII occurrences across enabled categories.

    Returns a dict mapping category name to list of detected raw matches.
    """
    if not text:
        return {}

    active_cats = _normalize_categories(categories)
    results: dict[str, list[str]] = {}

    for cat in CATEGORIES:
        if cat in active_cats:
            pattern = RULES_MAP[cat]
            matches = [m.group(0) for m in pattern.finditer(text)]
            if matches:
                results[cat] = matches

    return results


def mask_pii(
    text: str,
    categories: Sequence[str] | Mapping[str, bool] | None = None,
) -> str:
    """Perform irreversible one-way masking using typed tokens [REDACTED:<category>].

    Only transforms enabled categories. Pure function with zero side effects.
    """
    if not text:
        return text

    active_cats = _normalize_categories(categories)
    masked_text = text

    # Process in prioritized order (API keys and Credit Cards before Email and Phone)
    for cat in ("api_key", "credit_card", "email", "phone", "ip_address"):
        if cat in active_cats:
            pattern = RULES_MAP[cat]
            token = format_redacted_token(cat)
            masked_text = pattern.sub(token, masked_text)

    return masked_text
