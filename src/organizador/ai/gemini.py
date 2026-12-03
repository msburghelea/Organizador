"""Google Gemini provider, using the official ``google-genai`` SDK.

Designed for the free tier: every analysis is a single request when possible,
"test connection" does not spend generation quota, and quota errors are
explained in plain words (per-minute limits are retried automatically).
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from .base import AIError

log = logging.getLogger(__name__)

DEFAULT_MODEL = "gemini-3.5-flash-lite"  # the most generous free-tier quota
SUGGESTED_MODELS = [
    ("gemini-3.5-flash-lite", "rápido, el que más peticiones gratis permite"),
    ("gemini-3.8-flash", "más listo, pero muy pocas peticiones gratis al día"),
]
API_KEY_URL = "https://aistudio.google.com/apikey"
RATE_LIMITS_URL = "https://aistudio.google.com/rate-limit"

_TIMEOUT_MS = 90_000
_MAX_RETRIES = 2


class GeminiProvider:
    name = "Gemini"

    def __init__(self, api_key: str, model: str = DEFAULT_MODEL, *, client: Any = None) -> None:
        if not api_key:
            raise AIError("Falta la clave de API de Gemini. Añádela en «Configurar IA».")
        self.model = model or DEFAULT_MODEL
        self._client = client or self._make_client(api_key)

    @staticmethod
    def _make_client(api_key: str) -> Any:
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:  # optional dependency
            raise AIError("Falta el paquete google-genai. Instálalo con: pip install google-genai") from exc
        return genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=_TIMEOUT_MS))

    # -------------------------------------------------------------- requests
    def check(self) -> None:
        """Confirm that the key and the model are valid without spending generation quota."""
        self._call(lambda: self._client.models.get(model=self.model))

    def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_json_schema=schema,
            temperature=0.2,  # consistent, predictable folder names
        )
        response = self._call(
            lambda: self._client.models.generate_content(model=self.model, contents=prompt, config=config)
        )
        text = getattr(response, "text", None)
        if not text:
            raise AIError("Gemini no ha devuelto ninguna respuesta. Prueba otra vez o cambia las instrucciones.")
        try:
            return json.loads(text)
        except ValueError as exc:
            raise AIError("Gemini ha devuelto una respuesta que no se puede leer. Prueba otra vez.") from exc

    def _call(self, request):
        """Run ``request``, retrying per-minute limits and temporary server errors."""
        for attempt in range(_MAX_RETRIES + 1):
            try:
                return request()
            except Exception as exc:  # noqa: BLE001 - translated below
                log.warning("Gemini (%s), intento %d: %r", self.model, attempt + 1, exc)
                error = translate_error(exc, self.model)
                wait = getattr(error, "retry_after", None)
                if wait is None or attempt == _MAX_RETRIES:
                    raise error from exc
                time.sleep(wait * (attempt + 1))
        raise AssertionError("unreachable")


# ------------------------------------------------------------------- errors
class RateLimited(AIError):
    """A temporary error worth retrying after ``retry_after`` seconds."""

    def __init__(self, message: str, retry_after: float | None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def _short(exc: Exception) -> str:
    """Google's own message, trimmed: shown to the user to help diagnose."""
    message = str(getattr(exc, "message", "") or exc).strip().splitlines()[0]
    return message[:160]


def _retry_delay(details: Any) -> float | None:
    """Read Google's RetryInfo ("retryDelay": "21s") from an error, if present."""
    match = re.search(r"retrydelay['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)s", str(details), re.IGNORECASE)
    return min(float(match.group(1)) + 1, 65) if match else None


def translate_error(exc: Exception, model: str) -> AIError:
    """Turn SDK and network errors into messages a user can act on."""
    if isinstance(exc, AIError):
        return exc
    code = getattr(exc, "code", None)
    text = f"{getattr(exc, 'message', '') or ''} {getattr(exc, 'details', '') or ''} {exc}".lower()

    if code is None:
        name = type(exc).__name__.lower()
        if "timeout" in name or "timed out" in text:
            return AIError("Gemini ha tardado demasiado en responder. Prueba otra vez.")
        if any(word in name for word in ("connect", "network")) or "connection" in text:
            return AIError("No hay conexión con Gemini. Revisa tu conexión a internet.")
        return AIError(f"Error inesperado al hablar con Gemini: {exc}")

    if code == 400 and ("api key" in text or "api_key" in text):
        return AIError("La clave de API no es válida. Revísala en «Configurar IA».")
    if code in (401, 403):
        return AIError("La clave de API no tiene permiso para usar Gemini. Crea una nueva en Google AI Studio.")
    if code == 404:
        return AIError(f"El modelo «{model}» no existe o ya no está disponible. Elige otro en «Configurar IA».")
    if code == 429:
        if "limit: 0" in text:
            return AIError(f"El modelo «{model}» no está incluido en el plan gratuito. Usa {DEFAULT_MODEL}.")
        if "perday" in text or "per day" in text or "per_day" in text:
            return AIError(
                f"Has usado todas las peticiones gratuitas de hoy con «{model}». "
                f"Prueba con {DEFAULT_MODEL} o espera a mañana (el límite se reinicia a medianoche, hora del Pacífico)."
            )
        delay = _retry_delay(text) or 20.0
        return RateLimited("Demasiadas peticiones seguidas a Gemini. Espera un minuto y vuelve a probar.", delay)
    if code >= 500:  # usually 503 "model overloaded": temporary, so it is retried
        return RateLimited(
            f"Gemini no ha podido responder (error {code}: {_short(exc)}). "
            "Suele ser temporal: prueba otra vez en unos minutos o cambia de modelo en «Configurar IA».",
            4.0,
        )
    return AIError(f"Gemini ha rechazado la petición ({code}): {getattr(exc, 'message', exc)}")
