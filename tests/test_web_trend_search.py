import requests
import pytest

from web_trend_search import (
    TAVILY_SEARCH_URL,
    WebTrendSearchError,
    search_current_trends,
)


class FakeResponse:
    def __init__(self, payload=None, status_code=200, ok=True):
        self._payload = payload or {}
        self.status_code = status_code
        self.ok = ok
        self.text = "sensitive provider payload"

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses=None, error=None):
        self.responses = list(responses or [])
        self.error = error
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.error:
            raise self.error
        return self.responses.pop(0)


def test_searches_one_time_per_selected_platform_and_returns_cited_sources():
    payload = {
        "answer": "Produtos citados nas páginas consultadas.",
        "results": [{
            "title": "Lista de produtos em alta",
            "url": "https://news.example.com/trends",
            "content": "Resumo de sinais recentes.",
            "published_date": "2026-12-05",
        }],
    }
    session = FakeSession([FakeResponse(payload), FakeResponse(payload)])

    found = search_current_trends(
        "private-key",
        ["TikTok Shop", "Amazon"],
        time_range="month",
        keywords="casa e cozinha",
        session=session,
    )

    assert len(session.calls) == 2
    assert all(call[0] == TAVILY_SEARCH_URL for call in session.calls)
    first_headers = session.calls[0][1]["headers"]
    assert first_headers["Authorization"] == "Bearer private-key"
    first_body = session.calls[0][1]["json"]
    assert first_body["country"] == "brazil"
    assert first_body["time_range"] == "month"
    assert first_body["search_depth"] == "basic"
    assert "TikTok Shop" in first_body["query"]
    assert found[0]["answer"] == "Produtos citados nas páginas consultadas."
    assert found[1]["platform"] == "Amazon"
    assert found[0]["sources"][0]["published_date"] == "2026-12-05"
    assert "private-key" not in repr(found)


def test_rejects_unsafe_non_https_and_duplicate_sources():
    payload = {"results": [
        {"title": "Unsafe", "url": "http://plain.example/item", "content": "Ignored."},
        {"title": "Local", "url": "https://127.0.0.1/private", "content": "Ignored."},
        {"title": "No credentials", "url": "https://user:pass@example.com/a", "content": "Ignored."},
        {"title": "Valid", "url": "https://example.com/item", "content": "Shown."},
        {"title": "Duplicate", "url": "https://example.com/item", "content": "Duplicate."},
    ]}
    session = FakeSession([FakeResponse(payload)])

    result = search_current_trends("k", ["Shopee"], session=session)

    assert [source["title"] for source in result[0]["sources"]] == ["Valid"]


def test_missing_key_invalid_platform_and_period_fail_before_network_request():
    session = FakeSession()
    with pytest.raises(WebTrendSearchError, match="tavily_api_key"):
        search_current_trends("", ["Amazon"], session=session)
    with pytest.raises(WebTrendSearchError, match="plataforma"):
        search_current_trends("k", ["Mercado Livre"], session=session)
    with pytest.raises(WebTrendSearchError, match="Período"):
        search_current_trends("k", ["Amazon"], time_range="year", session=session)
    assert session.calls == []


def test_provider_errors_never_echo_key_or_response_body():
    session = FakeSession([FakeResponse(status_code=401, ok=False)])

    with pytest.raises(WebTrendSearchError) as exc:
        search_current_trends("private-key", ["Amazon"], session=session)

    assert "private-key" not in str(exc.value)
    assert "sensitive provider payload" not in str(exc.value)
    assert "tavily_api_key" in str(exc.value)


def test_rate_limit_error_is_actionable_and_request_exception_is_sanitized():
    limited = FakeSession([FakeResponse(status_code=429, ok=False)])
    with pytest.raises(WebTrendSearchError, match="créditos"):
        search_current_trends("k", ["Amazon"], session=limited)

    failed = FakeSession(error=requests.Timeout("private-key must not leak"))
    with pytest.raises(WebTrendSearchError) as exc:
        search_current_trends("private-key", ["Amazon"], session=failed)
    assert "private-key" not in str(exc.value)
    assert "Timeout" in str(exc.value)
