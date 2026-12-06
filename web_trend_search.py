"""On-demand web search for recent product-trend evidence via Tavily Search."""

from __future__ import annotations

import ipaddress
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests


TAVILY_SEARCH_URL = "https://api.tavily.com/search"
SUPPORTED_PLATFORMS = ("TikTok Shop", "Shopee", "Amazon")
TIME_RANGES = {"day", "week", "month"}
MAX_RESULTS_PER_PLATFORM = 5
MAX_KEYWORDS_LENGTH = 160


class WebTrendSearchError(ValueError):
    """Safe, user-facing error that never includes the API key or raw response."""


def _is_public_https_url(value: object) -> bool:
    if not isinstance(value, str) or len(value) > 2048:
        return False
    try:
        parsed = urlparse(value.strip())
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            return False
        host = parsed.hostname.rstrip(".").casefold()
        if host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost"):
            return False
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            return True
        return address.is_global
    except (TypeError, ValueError):
        return False


def _search_query(platform: str, keywords: str = "") -> str:
    platform_queries = {
        "TikTok Shop": "TikTok Shop Brasil nomes de produtos específicos em alta tendências recentes mais vendidos",
        "Shopee": "Shopee Brasil nomes de produtos específicos mais vendidos em alta tendência recente",
        "Amazon": "Amazon Brasil nomes de produtos específicos em alta best sellers tendência recente",
    }
    base = platform_queries[platform]
    extra = " ".join(str(keywords or "").split())[:MAX_KEYWORDS_LENGTH]
    return f"{base} {extra}".strip()


def _normalize_results(payload: dict) -> list[dict[str, str]]:
    output: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for raw in payload.get("results", [])[:MAX_RESULTS_PER_PLATFORM]:
        if not isinstance(raw, dict):
            continue
        url = str(raw.get("url", "")).strip()
        if not _is_public_https_url(url) or url in seen_urls:
            continue
        title = " ".join(str(raw.get("title", "")).split())[:240]
        snippet = " ".join(str(raw.get("content", "")).split())[:900]
        if not title or not snippet:
            continue
        seen_urls.add(url)
        published_date = " ".join(str(raw.get("published_date") or "").split())[:40]
        output.append({
            "title": title,
            "url": url,
            "snippet": snippet,
            "published_date": published_date,
        })
    return output


def search_current_trends(
    api_key: str,
    platforms: list[str] | tuple[str, ...],
    *,
    time_range: str = "week",
    keywords: str = "",
    session=requests,
    timeout: int = 18,
) -> list[dict]:
    """Search recent web evidence for each requested platform.

    Makes one basic Tavily Search API request per platform (up to three),
    prioritizes Brazil, and returns only source-backed answer text and public
    HTTPS source links. The results are research leads, not marketplace sales
    figures or validated affiliate opportunities.
    """
    key = str(api_key or "").strip()
    if not key:
        raise WebTrendSearchError("Configure tavily_api_key nos Streamlit Secrets para habilitar a busca web.")
    if time_range not in TIME_RANGES:
        raise WebTrendSearchError("Período de busca inválido.")
    requested = list(dict.fromkeys(platforms))
    if not requested or any(platform not in SUPPORTED_PLATFORMS for platform in requested):
        raise WebTrendSearchError("Selecione pelo menos uma plataforma compatível.")

    normalized_keywords = " ".join(str(keywords or "").split())[:MAX_KEYWORDS_LENGTH]
    results: list[dict] = []
    for platform in requested:
        body = {
            "query": _search_query(platform, normalized_keywords),
            "topic": "general",
            "country": "brazil",
            "search_depth": "basic",
            "max_results": MAX_RESULTS_PER_PLATFORM,
            "time_range": time_range,
            "include_answer": "basic",
            "include_published_date": True,
        }
        try:
            response = session.post(
                TAVILY_SEARCH_URL,
                headers={
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                json=body,
                timeout=timeout,
            )
        except requests.RequestException as exc:
            raise WebTrendSearchError(
                f"A busca web falhou para {platform} ({type(exc).__name__}). Tente novamente mais tarde."
            ) from None

        if not response.ok:
            code = int(response.status_code)
            if code in {401, 403}:
                detail = "confira tavily_api_key nos Streamlit Secrets"
            elif code == 429 or code in {432, 433}:
                detail = "o limite de requisições ou créditos do provedor pode ter sido atingido"
            else:
                detail = "o provedor não concluiu a pesquisa"
            raise WebTrendSearchError(f"Busca indisponível para {platform} (HTTP {code}); {detail}.")

        try:
            payload = response.json()
        except (TypeError, ValueError):
            raise WebTrendSearchError(f"A resposta da busca para {platform} não pôde ser interpretada.") from None
        if not isinstance(payload, dict):
            raise WebTrendSearchError(f"A resposta da busca para {platform} veio em formato inesperado.")

        results.append({
            "platform": platform,
            "query": body["query"],
            "answer": " ".join(str(payload.get("answer") or "").split())[:5000],
            "sources": _normalize_results(payload),
            "searched_at": datetime.now(timezone.utc).isoformat(),
        })
    return results
