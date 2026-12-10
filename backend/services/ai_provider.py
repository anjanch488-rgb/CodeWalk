"""Modular AI provider layer with Google Gemini and OpenAI-compatible adapters."""

from __future__ import annotations

import asyncio
import json
import re
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional, Tuple, Type, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from config import Settings, get_settings
from database import get_preferences

T = TypeVar("T", bound=BaseModel)

# Appended to every tutoring prompt so explanations stay beginner-friendly.
SIMPLE_ENGLISH = (
    " WRITING STYLE: explain like you are talking to a curious 12-year-old who has never coded. "
    "Use short sentences and everyday words. Avoid jargon; if you must use a technical word, "
    "explain it in a few plain words right away. Use a simple real-life comparison when it helps "
    "(a variable is a labelled box, a loop is doing the same chore again and again, a function is a recipe). "
    "Never write more than two short sentences per line explanation."
)


class AIProviderError(Exception):
    """Raised when an AI provider call fails or hits quota/rate limits."""

    def __init__(
        self,
        message: str,
        code: str = "provider_error",
        status_code: Optional[int] = None,
        retry_after: Optional[float] = None,
    ):
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.retry_after = retry_after


# --- Rate-limit cooldown: once a provider reports 429, skip further live calls briefly so one
# --- analyze request does not fire 4-5 doomed API calls in a row.
_COOLDOWN_UNTIL: Dict[str, float] = {}


def _start_cooldown(provider: str, seconds: Optional[float]) -> None:
    _COOLDOWN_UNTIL[provider] = time.monotonic() + min(max(seconds or 30.0, 5.0), 60.0)


def _raise_if_cooling_down(provider: str) -> None:
    remaining = _COOLDOWN_UNTIL.get(provider, 0.0) - time.monotonic()
    if remaining > 0:
        raise AIProviderError(
            f"AI provider rate limit active. Retry in about {int(remaining) + 1}s.",
            code="rate_limit",
            status_code=429,
            retry_after=remaining,
        )


def _retry_after_seconds(response: "httpx.Response") -> float:
    header = response.headers.get("retry-after")
    if header:
        try:
            return float(header)
        except ValueError:
            pass
    try:
        for detail in response.json().get("error", {}).get("details", []):
            delay = detail.get("retryDelay")
            if isinstance(delay, str) and delay.endswith("s"):
                return float(delay[:-1])
    except (ValueError, AttributeError, TypeError):
        pass
    return 0.0


def _model_candidates(configured: str) -> list:
    chain = [configured, "gemini-flash-latest", "gemini-flash-lite-latest"]
    seen, out = set(), []
    for m in chain:
        if m and m not in seen:
            seen.add(m)
            out.append(m)
    return out


class BaseAIProvider(ABC):
    """Abstract base class so additional LLM providers can be plugged in cleanly."""

    name: str

    @abstractmethod
    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: Type[T],
        temperature: float = 0.2,
    ) -> T:
        """Generate structured JSON output validated against a Pydantic model."""

    @abstractmethod
    async def check_connection(self) -> Tuple[bool, str]:
        """Verify credentials and endpoint reachability without exposing secrets."""


class GeminiProvider(BaseAIProvider):
    """Google Gemini REST API provider (free tier available with Google AI Studio quotas)."""

    name = "gemini"

    def __init__(self, api_key: str, model: str, base_url: str, timeout: float):
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: Type[T],
        temperature: float = 0.2,
    ) -> T:
        if not self.api_key or self.api_key == "your_gemini_api_key_here":
            raise AIProviderError("Gemini API key is not configured.", code="missing_key")

        _raise_if_cooling_down("gemini")
        schema_hint = json.dumps(schema.model_json_schema(), indent=2)

        last_error: Optional[AIProviderError] = None
        # Try the configured model first; if Google has retired/renamed it (404), try stable aliases.
        for model in _model_candidates(self.model):
            try:
                raw_text = await self._call_model(model, system_prompt, user_prompt, schema_hint, temperature)
                return _parse_json_into_schema(raw_text, schema)
            
            except AIProviderError as exc:
                last_error = exc
                if exc.code == "model_not_found":
                    continue
                # Try the next model if Gemini is temporarily overloaded.
                if exc.status_code in (500, 502, 503, 504):
                    continue
                if exc.code == "rate_limit":
                    _start_cooldown("gemini", exc.retry_after)
                raise
            except Exception as exc:  # never let an unexpected error become an opaque HTTP 500
                raise AIProviderError(
                    f"Unexpected error while calling Gemini: {exc.__class__.__name__}", code="unexpected_error"
                ) from exc
        raise last_error or AIProviderError("Gemini model unavailable.", code="model_not_found")

    async def _call_model(
        self, model: str, system_prompt: str, user_prompt: str, schema_hint: str, temperature: float
    ) -> str:
        url = f"{self.base_url}/models/{model}:generateContent"
        generation_config: Dict[str, Any] = {
            "temperature": temperature,
            "responseMimeType": "application/json",
            "maxOutputTokens": 8192,
        }
        # Gemini 2.5 Flash "thinks" by default; thinking tokens eat the output budget and truncate the JSON.
        if "2.5-flash" in model or model.startswith("gemini-flash"):
            generation_config["thinkingConfig"] = {"thinkingBudget": 0}

        payload: Dict[str, Any] = {
            "system_instruction": {
                "parts": [
                    {
                        "text": (
                            f"{system_prompt}\n\n"
                            "Return ONLY valid JSON matching this JSON Schema. "
                            "Do not wrap in markdown fences unless necessary.\n"
                            f"{schema_hint}"
                        )
                    }
                ]
            },
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": generation_config,
        }
        headers = {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}

        response: Optional[httpx.Response] = None
        for attempt in range(3):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.post(url, headers=headers, json=payload)
            except httpx.TimeoutException as exc:
                raise AIProviderError(
                    "Gemini API request timed out. Please try again or shorten the code.",
                    code="timeout",
                ) from exc
            except httpx.RequestError as exc:
                raise AIProviderError(
                    f"Network error contacting Gemini API: {exc.__class__.__name__}",
                    code="network_error",
                ) from exc

            # Transient overload / short rate-limit bursts: wait briefly and retry.
            if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                wait = _retry_after_seconds(response)
                if response.status_code == 429 and wait > 10:
                    break  # real quota exhaustion; retrying will not help
                await asyncio.sleep(min(wait if wait else 1.5 * (attempt + 1), 10))
                continue
            break

        assert response is not None
        status = response.status_code
        if status == 429:
            raise AIProviderError(
                "Gemini API rate limit or free-tier quota exceeded. Wait a minute or check your Google AI Studio quota.",
                code="rate_limit",
                status_code=429,
                retry_after=_retry_after_seconds(response) or 30.0,
            )
        detail = _extract_error_message(response) if status >= 400 else ""
        if status in (401, 403) or (status == 400 and "api key" in detail.lower()):
            raise AIProviderError(
                "Gemini API key was rejected. Check GEMINI_API_KEY in backend/.env and restart the backend.",
                code="auth_error",
                status_code=status,
            )
        if status == 404:
            raise AIProviderError(
                f"Gemini model '{model}' was not found (it may have been retired).",
                code="model_not_found",
                status_code=404,
            )
        if status >= 400:
            raise AIProviderError(
                f"Gemini API error ({status}): {detail}",
                code="api_error",
                status_code=status,
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise AIProviderError("Gemini returned a non-JSON response.", code="parse_error") from exc
        return _extract_gemini_text(data)

    async def check_connection(self) -> Tuple[bool, str]:
        if not self.api_key or self.api_key == "your_gemini_api_key_here":
            return False, "Gemini API key not configured in backend/.env."
        url = f"{self.base_url}/models/{self.model}"
        try:
            async with httpx.AsyncClient(timeout=min(self.timeout, 10.0)) as client:
                resp = await client.get(url, headers={"x-goog-api-key": self.api_key})
            if resp.status_code == 200:
                return True, f"Connected to Gemini ({self.model})."
            if resp.status_code == 429:
                return False, "Gemini quota/rate limit currently active (HTTP 429)."
            if resp.status_code in (401, 403):
                return False, "Gemini API key rejected (HTTP 401/403)."
            return False, f"Gemini check returned HTTP {resp.status_code}."
        except httpx.TimeoutException:
            return False, "Gemini connection check timed out."
        except httpx.RequestError as exc:
            return False, f"Network unreachable: {exc.__class__.__name__}."


class OpenAICompatibleProvider(BaseAIProvider):
    """Adapter for OpenAI-compatible chat completions APIs."""

    name = "openai_compatible"

    def __init__(self, api_key: str, model: str, base_url: str, timeout: float):
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: Type[T],
        temperature: float = 0.2,
    ) -> T:
        if not self.api_key:
            raise AIProviderError("OpenAI-compatible API key is not configured.", code="missing_key")

        url = f"{self.base_url}/chat/completions"
        schema_hint = json.dumps(schema.model_json_schema(), indent=2)

        payload: Dict[str, Any] = {
            "model": self.model,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        f"{system_prompt}\n\n"
                        "Respond ONLY with valid JSON matching this JSON Schema:\n"
                        f"{schema_hint}"
                    ),
                },
                {"role": "user", "content": user_prompt},
            ],
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
        except httpx.TimeoutException as exc:
            raise AIProviderError("AI provider request timed out.", code="timeout") from exc
        except httpx.RequestError as exc:
            raise AIProviderError(
                f"Network error contacting AI provider: {exc.__class__.__name__}",
                code="network_error",
            ) from exc

        if response.status_code == 429:
            raise AIProviderError(
                "AI provider rate limit or quota exceeded.",
                code="rate_limit",
                status_code=429,
            )
        if response.status_code in (401, 403):
            raise AIProviderError(
                "AI provider authentication failed. Check OPENAI_API_KEY.",
                code="auth_error",
                status_code=response.status_code,
            )
        if response.status_code >= 400:
            detail = _extract_error_message(response)
            raise AIProviderError(
                f"AI provider error ({response.status_code}): {detail}",
                code="api_error",
                status_code=response.status_code,
            )

        data = response.json()
        try:
            raw_text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AIProviderError("Unexpected response structure from OpenAI-compatible API.", code="parse_error") from exc
        return _parse_json_into_schema(raw_text, schema)

    async def check_connection(self) -> Tuple[bool, str]:
        if not self.api_key:
            return False, "OpenAI-compatible API key not configured."
        url = f"{self.base_url}/models"
        try:
            async with httpx.AsyncClient(timeout=min(self.timeout, 10.0)) as client:
                resp = await client.get(url, headers={"Authorization": f"Bearer {self.api_key}"})
            if resp.status_code == 200:
                return True, f"Connected to OpenAI-compatible endpoint ({self.model})."
            return False, f"Endpoint returned HTTP {resp.status_code}."
        except httpx.RequestError as exc:
            return False, f"Network unreachable: {exc.__class__.__name__}."


def get_active_provider(settings: Optional[Settings] = None) -> BaseAIProvider:
    """Instantiate the currently configured AI provider using saved non-secret preferences + env secrets."""
    cfg = settings or get_settings()
    prefs = get_preferences()
    provider_name = str(prefs.get("ai_provider") or cfg.ai_provider).lower()
    model_override = str(prefs.get("model") or "").strip()

    if provider_name == "openai_compatible":
        return OpenAICompatibleProvider(
            api_key=cfg.openai_api_key,
            model=model_override or cfg.openai_model,
            base_url=cfg.openai_base_url,
            timeout=cfg.ai_timeout_seconds,
        )

    return GeminiProvider(
        api_key=cfg.gemini_api_key,
        model=model_override or cfg.gemini_model,
        base_url=cfg.gemini_base_url,
        timeout=cfg.ai_timeout_seconds,
    )


def _extract_gemini_text(data: Dict[str, Any]) -> str:
    try:
        candidates = data.get("candidates") or []
        parts = candidates[0]["content"]["parts"]
        return "".join(part.get("text", "") for part in parts)
    except (IndexError, KeyError, TypeError) as exc:
        raise AIProviderError("Gemini returned an empty or blocked response.", code="empty_response") from exc


def _extract_error_message(response: httpx.Response) -> str:
    try:
        body = response.json()
        if isinstance(body, dict) and "error" in body:
            err = body["error"]
            if isinstance(err, dict):
                return str(err.get("message") or err.get("status") or response.text[:200])
            return str(err)
    except ValueError:
        pass
    return response.text[:200]


def _parse_json_into_schema(raw_text: str, schema: Type[T]) -> T:
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        # Attempt to locate outermost JSON object
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(cleaned[start : end + 1])
            except json.JSONDecodeError as exc:
                raise AIProviderError("AI response was not valid JSON.", code="invalid_json") from exc
        else:
            raise AIProviderError("AI response was not valid JSON.", code="invalid_json")

    try:
        return schema.model_validate(parsed)
    except ValidationError as exc:
        raise AIProviderError(f"AI JSON did not match expected schema: {exc.error_count()} validation issues.", code="schema_mismatch") from exc
