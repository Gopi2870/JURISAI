"""
WatsonX API client — wraps the IBM watsonx.ai chat REST endpoint.
All agents use this single client for consistency.
"""

import logging
import threading
import time
import requests
import config

logger = logging.getLogger(__name__)

_RETRYABLE_STATUS_CODES = {429, 502, 503, 504}
_DEFAULT_MAX_RETRIES = 3
_DEFAULT_BACKOFF_BASE = 0.5


class WatsonXError(RuntimeError):
    """Base error raised by the WatsonX client."""


class WatsonXConfigError(WatsonXError):
    """Raised when required WatsonX credentials or config are missing."""


class WatsonXRequestError(WatsonXError):
    """Raised when WatsonX API calls fail or return unexpected payloads."""


# ── IAM token cache (avoids a round-trip on every request) ──────────────────
_token_cache: dict = {"token": "", "expires_at": 0.0}
_token_lock = threading.Lock()


def invalidate_token_cache() -> None:
    """Clear the cached IAM token so the next call forces a refresh."""
    with _token_lock:
        _token_cache["token"] = ""
        _token_cache["expires_at"] = 0.0


def _validate_credentials() -> None:
    if not (config.WATSONX_API_KEY or "").strip():
        raise WatsonXConfigError("WATSONX_API_KEY is not configured")
    if not (config.WATSONX_PROJECT_ID or "").strip():
        raise WatsonXConfigError("WATSONX_PROJECT_ID is not configured")


def _get_iam_token(force_refresh: bool = False) -> str:
    """
    Exchange the API key for a short-lived IAM bearer token.
    Caches the token and only refreshes when it's within 60 s of expiry.
    """
    _validate_credentials()

    with _token_lock:
        if not force_refresh and _token_cache["token"] and time.time() < _token_cache["expires_at"] - 60:
            return _token_cache["token"]

        try:
            resp = requests.post(
                "https://iam.cloud.ibm.com/identity/token",
                data={
                    "grant_type": "urn:ibm:params:oauth:grant-type:apikey",
                    "apikey": config.WATSONX_API_KEY,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as exc:
            raise WatsonXRequestError(f"IAM token exchange failed: {exc}") from exc
        except ValueError as exc:
            raise WatsonXRequestError("Invalid JSON in IAM token response") from exc

        access_token = data.get("access_token")
        if not access_token:
            raise WatsonXRequestError("IAM response missing access_token")

        _token_cache["token"] = access_token
        _token_cache["expires_at"] = time.time() + int(data.get("expires_in", 3600))
        return _token_cache["token"]


def _extract_reply(data: dict) -> str:
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise WatsonXRequestError("Malformed response payload from WatsonX") from exc
    if not isinstance(content, str):
        raise WatsonXRequestError("WatsonX response content is not a string")
    return content


def chat(
    messages: list[dict],
    system_prompt: str = "",
    max_tokens: int = config.DEFAULT_MAX_TOKENS,
    temperature: float = config.DEFAULT_TEMPERATURE,
    max_retries: int = _DEFAULT_MAX_RETRIES,
    _bypass_provider_dispatch: bool = False,
) -> str:
    """
    Send a chat request to IBM WatsonX granite model with retry and token refresh.

    Args:
        messages:      List of {"role": "user"|"assistant", "content": "..."}.
        system_prompt: Optional system message prepended to the conversation.
        max_tokens:    Maximum tokens to generate.
        temperature:   Sampling temperature (lower = more deterministic).
        max_retries:   Maximum attempts for transient errors.

    Returns:
        The assistant reply as a plain string.
    """
    if not _bypass_provider_dispatch and getattr(config, "AI_PROVIDER", "watsonx").lower() in ("mock", "offline"):
        from services.ai_provider import OfflineMockProvider

        return OfflineMockProvider().chat(messages, system_prompt, max_tokens, temperature)

    _validate_credentials()

    all_messages = []
    if system_prompt:
        all_messages.append({"role": "system", "content": system_prompt})
    all_messages.extend(messages)

    payload = {
        "model_id": config.WATSONX_MODEL_ID,
        "project_id": config.WATSONX_PROJECT_ID,
        "messages": all_messages,
        "parameters": {
            "max_new_tokens": max_tokens,
            "temperature": temperature,
        },
    }

    attempts = max(1, max_retries)
    refreshed_token = False
    last_error: Exception | None = None

    for attempt in range(attempts):
        token = _get_iam_token(force_refresh=refreshed_token and attempt > 0)
        try:
            resp = requests.post(
                config.CHAT_ENDPOINT,
                json=payload,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                timeout=60,
            )
            if resp.status_code == 401 and not refreshed_token:
                logger.warning("WatsonX returned 401; invalidating IAM token cache and retrying.")
                invalidate_token_cache()
                refreshed_token = True
                continue

            if resp.status_code in _RETRYABLE_STATUS_CODES and attempt < attempts - 1:
                delay = _DEFAULT_BACKOFF_BASE * (2 ** attempt)
                logger.warning(
                    "WatsonX transient HTTP %s (attempt %d/%d); retrying in %.2fs",
                    resp.status_code,
                    attempt + 1,
                    attempts,
                    delay,
                )
                time.sleep(delay)
                continue

            resp.raise_for_status()
            return _extract_reply(resp.json())

        except (requests.Timeout, requests.ConnectionError) as exc:
            last_error = exc
            if attempt < attempts - 1:
                delay = _DEFAULT_BACKOFF_BASE * (2 ** attempt)
                logger.warning(
                    "WatsonX network error (%s) on attempt %d/%d; retrying in %.2fs",
                    type(exc).__name__,
                    attempt + 1,
                    attempts,
                    delay,
                )
                time.sleep(delay)
                continue
            raise WatsonXRequestError(f"WatsonX request failed after {attempts} attempts: {exc}") from exc
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else "unknown"
            raise WatsonXRequestError(f"WatsonX HTTP error {status}: {exc}") from exc
        except ValueError as exc:
            raise WatsonXRequestError("Invalid JSON in WatsonX chat response") from exc

    raise WatsonXRequestError(f"WatsonX request failed: {last_error}")
