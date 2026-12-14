"""Tests for PR #6: WatsonX client credential validation, token refresh, and retry."""

from unittest.mock import MagicMock, patch
import pytest
import requests

import config
import watsonx_client


@pytest.fixture(autouse=True)
def reset_token_cache(monkeypatch):
    watsonx_client.invalidate_token_cache()
    monkeypatch.setattr(config, "WATSONX_API_KEY", "test-api-key")
    monkeypatch.setattr(config, "WATSONX_PROJECT_ID", "test-project-id")
    yield
    watsonx_client.invalidate_token_cache()


def _resp(status_code=200, json_data=None):
    r = MagicMock()
    r.status_code = status_code
    r.json.return_value = json_data or {}
    if status_code >= 400:
        err = requests.HTTPError(f"HTTP {status_code}", response=r)
        r.raise_for_status.side_effect = err
    else:
        r.raise_for_status.return_value = None
    return r


def test_missing_api_key_raises_config_error(monkeypatch):
    monkeypatch.setattr(config, "WATSONX_API_KEY", "")
    with pytest.raises(watsonx_client.WatsonXConfigError):
        watsonx_client.chat([{"role": "user", "content": "hi"}])


def test_missing_project_id_raises_config_error(monkeypatch):
    monkeypatch.setattr(config, "WATSONX_PROJECT_ID", "   ")
    with pytest.raises(watsonx_client.WatsonXConfigError):
        watsonx_client.chat([{"role": "user", "content": "hi"}])


def test_chat_caches_iam_token_and_returns_content():
    iam_resp = _resp(200, {"access_token": "tok-1", "expires_in": 3600})
    chat_resp = _resp(200, {"choices": [{"message": {"content": "Legal reply"}}]})

    with patch("watsonx_client.requests.post", side_effect=[iam_resp, chat_resp, chat_resp]) as mock_post:
        r1 = watsonx_client.chat([{"role": "user", "content": "q1"}], system_prompt="sys")
        r2 = watsonx_client.chat([{"role": "user", "content": "q2"}])

    assert r1 == "Legal reply"
    assert r2 == "Legal reply"
    # 1 IAM call + 2 chat calls
    assert mock_post.call_count == 3


def test_chat_retries_on_429_and_succeeds():
    iam_resp = _resp(200, {"access_token": "tok-1", "expires_in": 3600})
    rate_limited = _resp(429, {})
    ok_resp = _resp(200, {"choices": [{"message": {"content": "Recovered"}}]})

    with patch("watsonx_client.time.sleep") as mock_sleep, patch(
        "watsonx_client.requests.post", side_effect=[iam_resp, rate_limited, ok_resp]
    ):
        reply = watsonx_client.chat([{"role": "user", "content": "hello"}], max_retries=3)

    assert reply == "Recovered"
    assert mock_sleep.call_count == 1


def test_chat_refreshes_token_on_401():
    iam_1 = _resp(200, {"access_token": "stale-tok", "expires_in": 3600})
    unauth = _resp(401, {})
    iam_2 = _resp(200, {"access_token": "fresh-tok", "expires_in": 3600})
    ok_resp = _resp(200, {"choices": [{"message": {"content": "Authorized"}}]})

    with patch(
        "watsonx_client.requests.post", side_effect=[iam_1, unauth, iam_2, ok_resp]
    ):
        reply = watsonx_client.chat([{"role": "user", "content": "hello"}])

    assert reply == "Authorized"


def test_chat_malformed_response_raises_request_error():
    iam_resp = _resp(200, {"access_token": "tok-1", "expires_in": 3600})
    bad_resp = _resp(200, {"unexpected": "shape"})

    with patch("watsonx_client.requests.post", side_effect=[iam_resp, bad_resp]):
        with pytest.raises(watsonx_client.WatsonXRequestError):
            watsonx_client.chat([{"role": "user", "content": "hello"}])
