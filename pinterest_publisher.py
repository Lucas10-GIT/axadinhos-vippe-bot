"""Publicação orgânica de Pins aprovados via Pinterest API v5.

Credenciais são recebidas por parâmetro; este módulo não lê nem grava secrets.
"""
from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

import requests
from affiliate_links import explicit_true
from market_localization import MarketContextError, build_localized_market_copies

CREATE_PIN_URL = "https://api.pinterest.com/v5/pins"


class PinterestPublisherError(RuntimeError):
    """Erro sanitizado ao preparar ou publicar um Pin."""


def _text(value: Any) -> str:
    if value is None:
        return ""
    try:
        if value != value:  # NaN
            return ""
    except (TypeError, ValueError):
        pass
    return str(value).strip()


def _valid_https_url(value: Any) -> bool:
    text = _text(value)
    if not text or any(character.isspace() for character in text):
        return False
    try:
        parsed = urlsplit(text)
        return (
            parsed.scheme.casefold() == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
        )
    except ValueError:
        return False


def build_pin_copy(row: Any) -> dict[str, str]:
    """Build the exact title and description used for an affiliate Pin."""
    try:
        localized = build_localized_market_copies(row)
    except MarketContextError as exc:
        raise PinterestPublisherError(str(exc)) from None
    description = localized["pinterest_description"]
    if len(description) > 800:
        raise PinterestPublisherError(
            "A descrição excede o limite de 800 caracteres; encurte o nome do produto."
        )
    return {"title": localized["pinterest_title"], "description": description}


def build_pin_payload(row: Any, board_id: str) -> dict[str, Any]:
    """Build a compliant image Pin; fail closed if the source is incomplete."""
    image = _text(row.get("imagem_url"))
    board = _text(board_id)
    copy = build_pin_copy(row)
    link = _text(row.get("link"))
    name = _text(row.get("nome"))
    if not explicit_true(row.get("aprovado_publicacao", False)):
        raise PinterestPublisherError(
            "Marque a única aprovação de publicação após confirmar o direito de uso desta imagem/arte."
        )
    if not _valid_https_url(image):
        raise PinterestPublisherError("Pinterest exige uma imagem pública HTTPS para criar o Pin.")
    if not board.isdigit():
        raise PinterestPublisherError("O Pinterest Board ID deve conter apenas números.")
    return {
        "board_id": board,
        "title": copy["title"],
        "description": copy["description"],
        "alt_text": f"Imagem do produto: {name}"[:500],
        "link": link,
        "media_source": {
            "source_type": "image_url",
            "url": image,
            "is_standard": True,
        },
    }


def send_pinterest_pin(
    row: Any,
    access_token: str,
    board_id: str,
    session=requests,
) -> dict[str, Any]:
    """Create one Pin through Pinterest API v5; never prints or returns token."""
    if not _text(access_token):
        raise PinterestPublisherError("Configure PINTEREST_ACCESS_TOKEN antes de publicar no Pinterest.")
    payload = build_pin_payload(row, board_id)
    try:
        response = session.post(
            CREATE_PIN_URL,
            headers={
                "Authorization": f"Bearer {_text(access_token)}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json=payload,
            timeout=30,
        )
        response.raise_for_status()
    except PinterestPublisherError:
        raise
    except Exception as exc:
        status = getattr(locals().get("response"), "status_code", "desconhecido")
        raise PinterestPublisherError(f"Pinterest não confirmou o envio (HTTP {status}).") from None

    try:
        result = response.json()
    except Exception:
        raise PinterestPublisherError("Pinterest retornou uma resposta que não pôde ser lida.") from None
    if not isinstance(result, dict) or not _text(result.get("id")):
        raise PinterestPublisherError("Pinterest não retornou o ID do Pin criado.")
    return result
