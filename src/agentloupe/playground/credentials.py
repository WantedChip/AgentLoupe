"""Re-export of Credential Manager."""

from agentloupe.services.credentials import (
    DEFAULT_KEYRING_SERVICE,
    CredentialManager,
    MissingCredentialError,
    get_credential_manager,
    reset_credential_manager,
)

__all__ = [
    "DEFAULT_KEYRING_SERVICE",
    "CredentialManager",
    "MissingCredentialError",
    "get_credential_manager",
    "reset_credential_manager",
]
