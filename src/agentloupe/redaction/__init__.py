"""AgentLoupe PII Redaction package."""

from __future__ import annotations

from agentloupe.redaction.pipeline import (
    DEFAULT_CATEGORIES,
    RedactionConfig,
    get_redaction_config,
    redact_attributes,
    redact_text,
    redact_value,
    reset_redaction_config,
    set_redaction_config,
)
from agentloupe.redaction.rules import (
    API_KEY_PATTERN,
    CATEGORIES,
    CREDIT_CARD_PATTERN,
    EMAIL_PATTERN,
    IP_ADDRESS_PATTERN,
    PHONE_PATTERN,
    detect_api_key,
    detect_credit_card,
    detect_email,
    detect_ip_address,
    detect_phone,
    detect_pii,
    format_redacted_token,
    mask_pii,
)

__all__ = [
    "API_KEY_PATTERN",
    "CATEGORIES",
    "CREDIT_CARD_PATTERN",
    "DEFAULT_CATEGORIES",
    "EMAIL_PATTERN",
    "IP_ADDRESS_PATTERN",
    "PHONE_PATTERN",
    "RedactionConfig",
    "detect_api_key",
    "detect_credit_card",
    "detect_email",
    "detect_ip_address",
    "detect_phone",
    "detect_pii",
    "format_redacted_token",
    "get_redaction_config",
    "mask_pii",
    "redact_attributes",
    "redact_text",
    "redact_value",
    "reset_redaction_config",
    "set_redaction_config",
]
