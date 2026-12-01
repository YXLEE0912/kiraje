"""Unit tests for app/services/ilmu_client.py with the OpenAI SDK mocked.

Never calls the real ILMU API.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from openai import APIStatusError, APIConnectionError

from app.services import ilmu_client as ic
from app.services.ilmu_client import IlmuClient, _data_uri, _strip_fences, get_ilmu_client


def make_client() -> IlmuClient:
    c = IlmuClient(api_key="test-key", base_url="https://api.ilmu.ai/v1", timeout=5)
    return c


def fake_completion(content: str, remaining: str | None = None):
    resp = MagicMock()
    resp.headers = {"x-ratelimit-remaining-requests": remaining} if remaining else {}
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        ratelimit=None,
        model_extra={},
        raw_response=resp,
    )


def api_error(status: int, headers: dict | None = None) -> APIStatusError:
    response = MagicMock()
    response.headers = headers or {}
    response.status_code = status
    return APIStatusError("err", response=response, body=None)


# ------------------------------------------------------------------ fences

@pytest.mark.parametrize(
    "raw,expected",
    [
        ('```json\n{"a": 1}\n```', '{"a": 1}'),
        ('```\n{"a": 1}\n```', '{"a": 1}'),
        ('{"a": 1}', '{"a": 1}'),
        ('  ```json\n{"a": 2}\n```  ', '{"a": 2}'),
        ('```json\n{"a": "```nested```"}\n', '{"a": "```nested```"}'),
    ],
)
def test_strip_fences(raw, expected):
    assert _strip_fences(raw) == expected


def test_strip_fences_plain_text_passthrough():
    assert _strip_fences("hello") == "hello"


# ------------------------------------------------------------------ data URIs

def test_data_uri_building():
    uri = _data_uri(b"\x89PNG...", "image/png")
    assert uri.startswith("data:image/png;base64,")
    import base64
    assert base64.b64decode(uri.split(",", 1)[1]) == b"\x89PNG..."


def test_data_uri_requires_mime():
    with pytest.raises(ic.IlmuError):
        _data_uri(b"x", "")


# ------------------------------------------------------------------ chat_json

def test_chat_json_plain_and_image(monkeypatch):
    client = make_client()
    called = {}

    def fake_create(**kwargs):
        called.update(kwargs)
        return fake_completion('```json\n{"a": 1}\n```', remaining="59")

    monkeypatch.setattr(client._client.chat.completions, "create", fake_create)
    result = client.chat_json("sys", "hello", images=[(b"img", "image/jpeg")])
    assert result == {"a": 1}
    # JSON mode + temperature 0 + image part as data URI
    assert called["response_format"] == {"type": "json_object"}
    assert called["temperature"] == 0
    content = called["messages"][1]["content"]
    assert content[0] == {"type": "text", "text": "hello"}
    assert content[1]["type"] == "image_url"
    assert content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert content[1]["image_url"]["detail"] == "auto"


def test_chat_json_parse_failure():
    client = make_client()
    with patch.object(client._client.chat.completions, "create",
                      return_value=fake_completion("not json at all")):
        with pytest.raises(ic.IlmuResponseError):
            client.chat_json("sys", "hi")


def test_chat_json_non_object_json():
    client = make_client()
    with patch.object(client._client.chat.completions, "create",
                      return_value=fake_completion('[1, 2, 3]')):
        with pytest.raises(ic.IlmuResponseError):
            client.chat_json("sys", "hi")


# ------------------------------------------------------------------ retries

def test_retry_on_rate_limit_exceeded(monkeypatch):
    client = make_client()
    sleeps: list[float] = []
    monkeypatch.setattr(ic.time, "sleep", lambda s: sleeps.append(s))
    responses = [
        api_error(429, {"Retry-After": "0.1", "x-ilmu-error-code": "rate_limit_exceeded"}),
        fake_completion('{"ok": true}', remaining="58"),
    ]
    calls = []

    def fake_create(**kwargs):
        calls.append(1)
        r = responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    with patch.object(client._client.chat.completions, "create", fake_create):
        assert client.chat_json("sys", "hi") == {"ok": True}
    assert len(calls) == 2
    assert sleeps == [0.1]  # honours Retry-After


def test_retry_exhaustion_on_5xx(monkeypatch):
    client = make_client()
    monkeypatch.setattr(ic.time, "sleep", lambda s: None)
    err = api_error(503)
    with patch.object(client._client.chat.completions, "create", side_effect=err):
        with pytest.raises(APIStatusError):
            client.chat_json("sys", "hi")
    # 3 attempts total


def test_no_retry_on_quota_exhausted(monkeypatch):
    client = make_client()
    sleeps: list[float] = []
    monkeypatch.setattr(ic.time, "sleep", lambda s: sleeps.append(s))
    err = api_error(429, {"x-ilmu-error-code": "billing.token_quota_exhausted"})
    calls = []

    def fake_create(**kwargs):
        calls.append(1)
        raise err

    with patch.object(client._client.chat.completions, "create", fake_create):
        with pytest.raises(ic.IlmuQuotaError):
            client.chat_json("sys", "hi")
    assert len(calls) == 1 and not sleeps  # raised immediately, never slept


def test_no_retry_on_402_billing_error(monkeypatch):
    client = make_client()
    monkeypatch.setattr(ic.time, "sleep", lambda s: None)
    calls = []

    def fake_create(**kwargs):
        calls.append(1)
        raise api_error(402)

    with patch.object(client._client.chat.completions, "create", fake_create):
        with pytest.raises(ic.IlmuQuotaError):
            client.chat_json("sys", "hi")
    assert len(calls) == 1


# ------------------------------------------------------------------ ocr / DI

def test_ocr_text_no_json_mode():
    client = make_client()
    called = {}

    def fake_create(**kwargs):
        called.update(kwargs)
        return fake_completion("LINE 1\nLINE 2")

    with patch.object(client._client.chat.completions, "create", fake_create):
        assert client.ocr_text(b"img", "image/png") == "LINE 1\nLINE 2"
    assert "response_format" not in called  # OCR model has no JSON mode


def test_get_ilmu_client_di():
    c = get_ilmu_client()
    assert isinstance(c, IlmuClient)
    assert c.base_url  # configured from settings


def test_key_never_logged(caplog):
    client = make_client()
    with patch.object(client._client.chat.completions, "create",
                      return_value=fake_completion('{"a": 1}', remaining="5")):
        import logging
        with caplog.at_level(logging.INFO, logger="kiraje.ilmu"):
            client.chat_json("sys", "hi")
    assert "test-key" not in caplog.text
