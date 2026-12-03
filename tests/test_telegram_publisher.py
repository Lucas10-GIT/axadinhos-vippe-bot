import pytest

from telegram_publisher import (
    TelegramPublisherError,
    build_telegram_payload,
    build_telegram_text,
    send_telegram_message,
)


ROW = {
    "nome": "Organizador de gaveta",
    "preco": "R$ 29,90",
    "link": "https://www.amazon.com.br/dp/B000000000?tag=axadinhos-20&utm_source=axadinhos",
    "market_country": "BR",
    "ad_language": "pt-BR",
    "market_reviewed": True,
    "categoria": "Casa",
    "chamada": "",
    "epn_promocao_aprovada": False,
}


class FakeResponse:
    status_code = 200

    def raise_for_status(self):
        return None

    def json(self):
        return {"ok": True, "result": {"message_id": 12345}}


class FakeSession:
    def __init__(self):
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return FakeResponse()


def test_telegram_text_preserves_affiliate_link_discloses_and_omits_static_amazon_price():
    text = build_telegram_text(ROW)
    assert ROW["link"] in text
    assert "Como participante do Programa de Associados da Amazon" in text
    assert "R$ 29,90" not in text
    assert "Consulte o preço e a disponibilidade atuais diretamente na Amazon." in text


def test_build_payload_requires_valid_configured_destination():
    payload = build_telegram_payload(ROW, "@axadinhosvippe")
    assert payload["chat_id"] == "@axadinhosvippe"
    assert payload["text"] == build_telegram_text(ROW)
    with pytest.raises(TelegramPublisherError, match="destino do Telegram"):
        build_telegram_payload(ROW, "bad chat")
    with pytest.raises(TelegramPublisherError, match="destino do Telegram"):
        build_telegram_payload(ROW, "123456789")


def test_telegram_uses_market_and_epn_promotion_approval_rules():
    ebay = {
        **ROW,
        "link": "https://www.ebay.com/itm/123?campid=1234567890",
        "market_country": "US",
        "ad_language": "en-US",
    }
    with pytest.raises(TelegramPublisherError, match="aprovação escrita aplicável"):
        build_telegram_text(ebay)
    approved = {**ebay, "epn_promocao_aprovada": True}
    assert approved["link"] in build_telegram_text(approved)


def test_send_telegram_message_returns_message_id_without_leaking_token():
    session = FakeSession()
    token = "123456:private-test-token"
    result = send_telegram_message(ROW, token, "-1001234567890", session)
    assert result == {"message_id": 12345}
    url, request = session.calls[0]
    assert url == f"https://api.telegram.org/bot{token}/sendMessage"
    assert request["json"]["chat_id"] == "-1001234567890"
    assert request["json"]["text"].endswith(ROW["link"])
    assert request["timeout"] == 30


def test_telegram_http_failure_does_not_include_bot_token_in_error():
    class FailedResponse(FakeResponse):
        status_code = 403

        def raise_for_status(self):
            raise RuntimeError("request failed")

    class FailedSession:
        def post(self, url, **kwargs):
            return FailedResponse()

    token = "123456:private-test-token"
    with pytest.raises(TelegramPublisherError) as error:
        send_telegram_message(ROW, token, "@axadinhosvippe", FailedSession())
    assert token not in str(error.value)
    assert "HTTP 403" in str(error.value)


def test_telegram_rejects_message_over_bot_api_limit():
    long_link = "https://www.amazon.com.br/dp/B000000000?tag=" + ("a" * 4000)
    long_row = {**ROW, "link": long_link}
    with pytest.raises(TelegramPublisherError, match="4096"):
        build_telegram_text(long_row)
