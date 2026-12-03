"""Store the API key in the operating system's credential store.

On Windows this is the Credential Manager (Administrador de credenciales),
so the key is never written to a plain file inside the project or the app data.
"""

from __future__ import annotations

import os

SERVICE = "Organizador"
GEMINI_KEY = "gemini_api_key"
ENV_VAR = "GEMINI_API_KEY"  # handy for development and the CLI


def get_api_key() -> str:
    try:
        import keyring

        stored = keyring.get_password(SERVICE, GEMINI_KEY)
    except Exception:  # no backend available: fall back to the environment
        stored = None
    return stored or os.environ.get(ENV_VAR, "")


def set_api_key(key: str) -> None:
    import keyring

    keyring.set_password(SERVICE, GEMINI_KEY, key.strip())


def delete_api_key() -> None:
    import keyring
    from keyring.errors import PasswordDeleteError

    try:
        keyring.delete_password(SERVICE, GEMINI_KEY)
    except PasswordDeleteError:
        pass  # nothing stored


def mask(key: str) -> str:
    """'AIzaSyD...x9Qk' style preview, never the full key."""
    return f"{key[:6]}…{key[-4:]}" if len(key) > 12 else "••••"
