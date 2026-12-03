"""Publicação de uma oferta aprovada no Telegram Bot API.

Credenciais são recebidas como parâmetros; este módulo não lê, grava ou imprime
secrets. A função usa a identidade do bot e um único destino configurado.
"""
from __future__ import annotations

import ipaddress
import re
from typing import Any
from urllib.parse import urlsplit

import requests
from market_localization import MarketContextError, build_localized_market_copies

TELEGRAM_API_BASE = "https://api.telegram.org"
REQUEST_TIMEOUT = 30
MAX_MESSAGE_CHARS = 4096


class TelegramPublisherError(RuntimeError):
    """Erro sanitizado ao preparar ou enviar uma mensagem ao Telegram."""


def _text(value: Any) -> str:
    if value is None:
        return ""
    try:
        if value != value:  # NaN/NA
            return ""
    except (TypeError, ValueError):
        return ""
    text = str(value).strip()
    return "" if text.casefold() in {"nan", "<na>"} else text


def _valid_https_url(value: Any) -> bool:
    text = _text(value)
    if not text or text != str(value) or any(character.isspace() for character in text):
        return False
    try:
        parsed = urlsplit(text)
        host = parsed.hostname
        if (
            parsed.scheme.casefold() != "https"
            or not host
            or parsed.username is not None
            or parsed.password is not None
        ):
            return False
        normalized_host = host.casefold().rstrip(".")
        if normalized_host in {"localhost", "localhost.localdomain"} or normalized_host.endswith(".local"):
            return False
        try:
            if not ipaddress.ip_address(normalized_host).is_global:
                return False
        except ValueError:
            pass
        _ = parsed.port
        return True
    except (ValueError, UnicodeError):
        return False


def _valid_chat_id(value: Any) -> bool:
    chat_id = _text(value)
    if not chat_id:
        return False
    if chat_id.startswith("@"):
        return re.fullmatch(r"@[A-Za-z][A-Za-z0-9_]{4,31}", chat_id) is not None
    # Positive numeric IDs identify private user chats; this publisher is scoped
    # to an authorized public channel or group only.
    return re.fullmatch(r"-[1-9][0-9]*", chat_id) is not None


def build_telegram_text(row: Any) -> str:
    """Build a localized offer with the original affiliate URL and disclosure."""
    try:
        localized = build_localized_market_copies(row)
    except MarketContextError as exc:
        raise TelegramPublisherError(str(exc)) from None
    except Exception:
        raise TelegramPublisherError("Não foi possível ler os dados do produto para o Telegram.") from None

    text = _text(localized.get("telegram"))
    if not text:
        raise TelegramPublisherError("Não foi possível preparar o texto aprovado para o Telegram.")
    if len(text) > MAX_MESSAGE_CHARS:
        raise TelegramPublisherError(
            f"A mensagem completa excede o limite de {MAX_MESSAGE_CHARS} caracteres do Telegram."
        )
    return text


def build_telegram_payload(row: Any, chat_id: Any) -> dict[str, str]:
    """Validate destination and return one plain-text Bot API payload."""
    destination = _text(chat_id)
    if not _valid_chat_id(destination):
        raise TelegramPublisherError(
            "O destino do Telegram deve ser um @username de canal/grupo ou um ID numérico negativo de grupo/canal."
        )
    return {
        "chat_id": destination,
        "text": build_telegram_text(row),
    }


def send_telegram_message(
    row: Any,
    bot_token: Any,
    chat_id: Any,
    session=requests,
) -> dict[str, Any]:
    """Send one message to the configured Telegram destination.

    Only the message ID is returned. HTTP errors are intentionally reduced to a
    status code because the token is part of the Bot API URL.
    """
    token = _text(bot_token)
    if not token:
        raise TelegramPublisherError("Configure o token do bot do Telegram antes de publicar.")
    payload = build_telegram_payload(row, chat_id)
    endpoint = f"{TELEGRAM_API_BASE}/bot{token}/sendMessage"
    try:
        response = session.post(endpoint, json=payload, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
    except Exception:
        raw_status = getattr(locals().get("response"), "status_code", None)
        status = str(raw_status) if isinstance(raw_status, int) and 100 <= raw_status <= 599 else "desconhecido"
        raise TelegramPublisherError(f"Telegram não confirmou o envio (HTTP {status}).") from None

    try:
        result = response.json()
    except Exception:
        raise TelegramPublisherError("Telegram retornou uma resposta que não pôde ser lida.") from None
    if not isinstance(result, dict) or result.get("ok") is not True:
        raise TelegramPublisherError("Telegram recusou a publicação da mensagem.")
    message = result.get("result")
    message_id = message.get("message_id") if isinstance(message, dict) else None
    if message_id is None or _text(message_id) == "":
        raise TelegramPublisherError("Telegram não retornou o ID da mensagem enviada.")
    return {"message_id": message_id}
