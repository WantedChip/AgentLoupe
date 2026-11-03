"""Local credential manager with environment, OS keychain, and file fallback."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_KEYRING_SERVICE = "agentloupe"


class MissingCredentialError(Exception):
    """Raised when required provider credentials cannot be resolved."""

    def __init__(self, provider: str, env_vars: list[str]) -> None:
        self.provider = provider
        self.env_vars = env_vars
        env_str = " or ".join(f"${v}" for v in env_vars)
        super().__init__(
            f"Missing API key for provider '{provider}'. "
            f"Please set the {env_str} environment variable, "
            f"store it in the OS keychain under service '{DEFAULT_KEYRING_SERVICE}', "
            f"or add it to ~/.config/agentloupe/credentials.json."
        )


class CredentialManager:
    """Manages LLM provider credentials across env vars, OS keychain, and local file."""

    PROVIDER_ENV_VARS: dict[str, list[str]] = {
        "openai": ["OPENAI_API_KEY", "AGENTLOUPE_OPENAI_API_KEY"],
        "anthropic": ["ANTHROPIC_API_KEY", "AGENTLOUPE_ANTHROPIC_API_KEY"],
        "ollama": ["OLLAMA_API_KEY", "AGENTLOUPE_OLLAMA_API_KEY"],
        "vllm": ["VLLM_API_KEY", "AGENTLOUPE_VLLM_API_KEY"],
    }

    PROVIDER_BASE_URL_ENV: dict[str, list[str]] = {
        "openai": ["OPENAI_BASE_URL", "OPENAI_API_BASE"],
        "anthropic": ["ANTHROPIC_BASE_URL"],
        "ollama": ["OLLAMA_BASE_URL", "OLLAMA_HOST"],
        "vllm": ["VLLM_BASE_URL"],
    }

    DEFAULT_BASE_URLS: dict[str, str] = {
        "openai": "https://api.openai.com/v1",
        "anthropic": "https://api.anthropic.com/v1",
        "ollama": "http://localhost:11434/v1",
        "vllm": "http://localhost:8000/v1",
    }

    def __init__(
        self,
        credentials_file: str | Path | None = None,
        keyring_service: str = DEFAULT_KEYRING_SERVICE,
    ) -> None:
        if credentials_file is not None:
            self.credentials_file = Path(credentials_file)
        elif os.environ.get("AGENTLOUPE_CREDENTIALS_FILE"):
            self.credentials_file = Path(os.environ["AGENTLOUPE_CREDENTIALS_FILE"])
        elif os.environ.get("AGENTLOUPE_CONFIG_DIR"):
            self.credentials_file = Path(os.environ["AGENTLOUPE_CONFIG_DIR"]) / "credentials.json"
        else:
            self.credentials_file = Path.home() / ".config" / "agentloupe" / "credentials.json"

        self.keyring_service = keyring_service

    def get_provider_env_vars(self, provider: str) -> list[str]:
        """Return candidate environment variables for a given provider."""
        p_norm = provider.lower().replace("-", "_")
        vars_list = list(self.PROVIDER_ENV_VARS.get(p_norm, []))
        std_var = f"{p_norm.upper()}_API_KEY"
        if std_var not in vars_list:
            vars_list.append(std_var)
        agy_var = f"AGENTLOUPE_{p_norm.upper()}_API_KEY"
        if agy_var not in vars_list:
            vars_list.append(agy_var)
        return vars_list

    def get_api_key(self, provider: str, explicit_key: str | None = None) -> str | None:
        """Resolve API key using the hierarchy:
        1. Explicit key
        2. Active environment variables
        3. OS keychain via keyring (graceful fallback)
        4. Local file fallback ~/.config/agentloupe/credentials.json
        """
        if explicit_key and explicit_key.strip():
            return explicit_key.strip()

        p_norm = provider.lower().replace("-", "_")

        # 1. Active environment variables
        for env_var in self.get_provider_env_vars(provider):
            val = os.environ.get(env_var)
            if val and val.strip():
                return val.strip()

        # 2. OS keychain via keyring
        try:
            import keyring
            key = keyring.get_password(self.keyring_service, p_norm)
            if key and key.strip():
                return key.strip()
        except Exception as exc:
            logger.debug("Keyring lookup failed or unavailable for %s: %s", provider, exc)

        # 3. Local file fallback
        file_creds = self._read_credentials_file()
        if p_norm in file_creds:
            entry = file_creds[p_norm]
            if isinstance(entry, str) and entry.strip():
                return entry.strip()
            if isinstance(entry, dict):
                k = entry.get("api_key") or entry.get("key") or entry.get("token")
                if k and isinstance(k, str) and k.strip():
                    return k.strip()

        return None

    def get_base_url(self, provider: str, explicit_base_url: str | None = None) -> str:
        """Resolve base URL for provider, checking explicit value, env, file, then defaults."""
        if explicit_base_url and explicit_base_url.strip():
            return self._normalize_base_url(provider, explicit_base_url.strip())

        p_norm = provider.lower().replace("-", "_")

        # Check env vars
        candidate_env = self.PROVIDER_BASE_URL_ENV.get(p_norm, [f"{p_norm.upper()}_BASE_URL"])
        for env_var in candidate_env:
            val = os.environ.get(env_var)
            if val and val.strip():
                return self._normalize_base_url(provider, val.strip())

        # Check local file
        file_creds = self._read_credentials_file()
        if p_norm in file_creds and isinstance(file_creds[p_norm], dict):
            b = file_creds[p_norm].get("base_url")
            if b and isinstance(b, str) and b.strip():
                return self._normalize_base_url(provider, b.strip())

        # Provider default
        default_url = self.DEFAULT_BASE_URLS.get(p_norm, "https://api.openai.com/v1")
        return default_url

    def require_api_key(self, provider: str, explicit_key: str | None = None) -> str:
        """Resolve API key or raise typed MissingCredentialError explaining how to add it."""
        key = self.get_api_key(provider, explicit_key=explicit_key)
        if key is None or not key.strip():
            raise MissingCredentialError(provider, self.get_provider_env_vars(provider))
        return key

    def save_credential(
        self,
        provider: str,
        api_key: str,
        base_url: str | None = None,
        use_keyring: bool = False,
    ) -> None:
        """Save credential to OS keychain or local credentials file."""
        p_norm = provider.lower().replace("-", "_")

        if use_keyring:
            try:
                import keyring
                keyring.set_password(self.keyring_service, p_norm, api_key)
                return
            except Exception as exc:
                logger.warning("Failed saving to keyring: %s. Falling back to credentials file.", exc)

        # Save to local file
        creds = self._read_credentials_file()
        if base_url:
            creds[p_norm] = {"api_key": api_key, "base_url": base_url}
        else:
            if isinstance(creds.get(p_norm), dict):
                creds[p_norm]["api_key"] = api_key
            else:
                creds[p_norm] = api_key

        self._write_credentials_file(creds)

    def _read_credentials_file(self) -> dict[str, Any]:
        """Read and parse credentials.json if it exists."""
        if not self.credentials_file.exists():
            return {}
        try:
            with open(self.credentials_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except Exception as exc:
            logger.warning("Failed to parse credentials file %s: %s", self.credentials_file, exc)
            return {}

    def _write_credentials_file(self, data: dict[str, Any]) -> None:
        """Write credentials.json with chmod 0600 on POSIX."""
        self.credentials_file.parent.mkdir(parents=True, exist_ok=True)
        content = json.dumps(data, indent=2) + "\n"

        if os.name != "nt":
            flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
            fd = os.open(str(self.credentials_file), flags, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(content)
            try:
                os.chmod(self.credentials_file, 0o600)
            except OSError:
                pass
        else:
            with open(self.credentials_file, "w", encoding="utf-8") as f:
                f.write(content)

    @staticmethod
    def _normalize_base_url(provider: str, url: str) -> str:
        """Normalize URL ensuring appropriate trailing path."""
        url = url.rstrip("/")
        p_norm = provider.lower().replace("-", "_")
        if p_norm == "ollama":
            if not url.endswith("/v1"):
                url = f"{url}/v1"
        return url


# Module-level default singleton
_DEFAULT_CREDENTIAL_MANAGER: CredentialManager | None = None


def get_credential_manager() -> CredentialManager:
    """Return or initialize the default CredentialManager singleton."""
    global _DEFAULT_CREDENTIAL_MANAGER
    if _DEFAULT_CREDENTIAL_MANAGER is None:
        _DEFAULT_CREDENTIAL_MANAGER = CredentialManager()
    return _DEFAULT_CREDENTIAL_MANAGER


def reset_credential_manager() -> None:
    """Reset the default CredentialManager singleton (primarily for testing)."""
    global _DEFAULT_CREDENTIAL_MANAGER
    _DEFAULT_CREDENTIAL_MANAGER = None
