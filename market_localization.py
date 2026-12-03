"""Market routing and localized draft templates for affiliate offers.

This module never resolves redirects or changes affiliate URLs. Opaque short/tracking
links require an explicit human confirmation of the destination market.
"""
from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

from affiliate_links import (
    affiliate_program,
    contains_amazon_price_claim,
    is_valid_affiliate_link,
    explicit_true,
)
from offer_copy import get_custom_callout

MARKETS = {
    "DE": {
        "name": "Alemanha",
        "default_language": "de-DE",
        "amazon_domains": {"amazon.de"},
        "ebay_domains": {"ebay.de"},
    },
    "BR": {
        "name": "Brasil",
        "default_language": "pt-BR",
        "amazon_domains": {"amazon.com.br"},
        "ebay_domains": {"ebay.com.br"},
        "shopee_domains": {"shopee.com.br"},
        "mercadolivre_domains": {"mercadolivre.com.br"},
    },
    "US": {
        "name": "Estados Unidos",
        "default_language": "en-US",
        "amazon_domains": {"amazon.com"},
        "ebay_domains": {"ebay.com"},
    },
    "UK": {
        "name": "Reino Unido",
        "default_language": "en-GB",
        "amazon_domains": {"amazon.co.uk"},
        "ebay_domains": {"ebay.co.uk"},
    },
    "FR": {
        "name": "França",
        "default_language": "fr-FR",
        "amazon_domains": {"amazon.fr"},
        "ebay_domains": {"ebay.fr"},
    },
    "IT": {
        "name": "Itália",
        "default_language": "it-IT",
        "amazon_domains": {"amazon.it"},
        "ebay_domains": {"ebay.it"},
    },
    "ES": {
        "name": "Espanha",
        "default_language": "es-ES",
        "amazon_domains": {"amazon.es"},
        "ebay_domains": {"ebay.es"},
    },
}

LANGUAGES = {
    "pt-BR": {"label": "Português (Brasil)", "base": "pt"},
    "de-DE": {"label": "Deutsch", "base": "de"},
    "en-US": {"label": "English (US)", "base": "en"},
    "en-GB": {"label": "English (UK)", "base": "en"},
    "fr-FR": {"label": "Français", "base": "fr"},
    "it-IT": {"label": "Italiano", "base": "it"},
    "es-ES": {"label": "Español", "base": "es"},
}

# Country classification for every direct marketplace domain accepted by
# affiliate_links.py. Only MARKETS are selectable/templated; known but unconfigured
# countries are still detected so a manual checkbox cannot override a mismatch.
DIRECT_DOMAIN_COUNTRIES = {
    "amazon.com.br": "BR", "ebay.com.br": "BR", "shopee.com.br": "BR",
    "mercadolivre.com.br": "BR",
    "amazon.com": "US", "ebay.com": "US",
    "amazon.ca": "CA", "ebay.ca": "CA",
    "amazon.com.mx": "MX",
    "amazon.co.uk": "UK", "ebay.co.uk": "UK",
    "amazon.de": "DE", "ebay.de": "DE",
    "amazon.fr": "FR", "ebay.fr": "FR",
    "amazon.it": "IT", "ebay.it": "IT",
    "amazon.es": "ES", "ebay.es": "ES",
    "amazon.nl": "NL", "ebay.nl": "NL",
    "amazon.se": "SE",
    "amazon.pl": "PL", "ebay.pl": "PL",
    "amazon.com.au": "AU", "ebay.com.au": "AU",
    "amazon.co.jp": "JP", "ebay.co.jp": "JP",
    "amazon.in": "IN",
    "amazon.sg": "SG", "ebay.com.sg": "SG",
    "amazon.ae": "AE",
    "amazon.sa": "SA",
    "amazon.com.tr": "TR",
    "amazon.eg": "EG",
    "ebay.be": "BE",
    "ebay.at": "AT",
    "ebay.ch": "CH",
    "ebay.ie": "IE",
    "ebay.com.my": "MY",
    "ebay.ph": "PH",
}

_COPY = {
    "pt": {
        "intro": "Olha esta oferta:",
        "whatsapp_cta": "Confira aqui",
        "whatsapp_amazon_cta": "Confira aqui na Amazon",
        "whatsapp_ebay_cta": "Confira aqui no eBay",
        "whatsapp_shopee_cta": "Confira na Shopee",
        "whatsapp_mercadolivre_cta": "Confira no Mercado Livre",
        "instagram_cta": "Link da oferta na bio.",
        "tiktok_cta": "Acesse pelo link do perfil.",
        "amazon_price": "Consulte o preço e a disponibilidade atuais diretamente na Amazon.",
        "ebay_price": "Consulte o preço e a disponibilidade atuais diretamente no eBay.",
        "shopee_price": "Consulte o preço e a disponibilidade atuais diretamente na Shopee.",
        "mercadolivre_price": "Consulte o preço e a disponibilidade atuais diretamente no Mercado Livre.",
        "amazon_disclosure": "Como participante do Programa de Associados da Amazon, sou remunerado pelas compras qualificadas efetuadas.",
        "ebay_disclosure": "Publicidade | Link de afiliado eBay: posso receber comissão por compras qualificadas.",
        "shopee_disclosure": "Publicidade | Link de afiliado Shopee: posso receber comissão por compras qualificadas.",
        "mercadolivre_disclosure": "Publicidade | Link de afiliado Mercado Livre: posso receber comissão por compras qualificadas.",
        "tags": "#Ofertas #Achadinhos",
        "tiktok_reminder": "Antes de publicar, ative a divulgação de conteúdo comercial aplicável no TikTok.",
        "ebay_messaging_warning": "Não use o formato de mensagem eBay sem aprovação escrita EPN específica para mensageria.",
    },
    "de": {
        "intro": "Entdecke dieses Angebot:",
        "whatsapp_cta": "Hier geht's zum Angebot",
        "whatsapp_amazon_cta": "Zum Angebot bei Amazon",
        "whatsapp_ebay_cta": "Zum Angebot bei eBay",
        "whatsapp_shopee_cta": "Bei Shopee ansehen",
        "whatsapp_mercadolivre_cta": "Bei Mercado Livre ansehen",
        "instagram_cta": "Link zum Angebot in der Bio.",
        "tiktok_cta": "Zum Angebot über den Link im Profil.",
        "amazon_price": "Preis und Verfügbarkeit bitte direkt bei Amazon prüfen.",
        "ebay_price": "Preis und Verfügbarkeit bitte direkt bei eBay prüfen.",
        "shopee_price": "Preis und Verfügbarkeit bitte direkt bei Shopee prüfen.",
        "mercadolivre_price": "Preis und Verfügbarkeit bitte direkt bei Mercado Livre prüfen.",
        "amazon_disclosure": "Werbung | Amazon-Affiliate-Link: Bei qualifizierten Käufen kann ich eine Provision erhalten.",
        "ebay_disclosure": "Werbung | eBay-Affiliate-Link: Bei qualifizierten Käufen kann ich eine Provision erhalten.",
        "shopee_disclosure": "Werbung | Shopee-Affiliate-Link: Bei qualifizierten Käufen kann ich eine Provision erhalten.",
        "mercadolivre_disclosure": "Werbung | Mercado Livre-Affiliate-Link: Bei qualifizierten Käufen kann ich eine Provision erhalten.",
        "tags": "#Angebot #Fundstücke",
        "tiktok_reminder": "Aktiviere vor dem Posten die passende Kennzeichnung für kommerzielle Inhalte auf TikTok.",
        "ebay_messaging_warning": "Verwende eBay-Nachrichtenformate nur mit gesonderter schriftlicher EPN-Genehmigung für Nachrichten.",
    },
    "en": {
        "intro": "Take a look at this find:",
        "whatsapp_cta": "See the offer",
        "whatsapp_amazon_cta": "See it on Amazon",
        "whatsapp_ebay_cta": "See it on eBay",
        "whatsapp_shopee_cta": "See it on Shopee",
        "whatsapp_mercadolivre_cta": "See it on Mercado Livre",
        "instagram_cta": "Offer link in bio.",
        "tiktok_cta": "Find it through the profile link.",
        "amazon_price": "Check the current price and availability directly on Amazon.",
        "ebay_price": "Check the current price and availability directly on eBay.",
        "shopee_price": "Check the current price and availability directly on Shopee.",
        "mercadolivre_price": "Check the current price and availability directly on Mercado Livre.",
        "amazon_disclosure": "Advertisement | Amazon affiliate link: I may earn a commission from qualifying purchases.",
        "ebay_disclosure": "Advertisement | eBay affiliate link: I may earn a commission from qualifying purchases.",
        "shopee_disclosure": "Advertisement | Shopee affiliate link: I may earn a commission from qualifying purchases.",
        "mercadolivre_disclosure": "Advertisement | Mercado Livre affiliate link: I may earn a commission from qualifying purchases.",
        "tags": "#Deals #Finds",
        "tiktok_reminder": "Before posting, enable TikTok's applicable commercial content disclosure.",
        "ebay_messaging_warning": "Do not use eBay messaging formats without separate written EPN approval for messaging.",
    },
    "fr": {
        "intro": "À découvrir :",
        "whatsapp_cta": "Voir l'offre",
        "whatsapp_amazon_cta": "Voir sur Amazon",
        "whatsapp_ebay_cta": "Voir sur eBay",
        "whatsapp_shopee_cta": "Voir sur Shopee",
        "whatsapp_mercadolivre_cta": "Voir sur Mercado Livre",
        "instagram_cta": "Lien de l'offre dans la bio.",
        "tiktok_cta": "Retrouvez l'offre via le lien du profil.",
        "amazon_price": "Vérifiez le prix et la disponibilité actuels directement sur Amazon.",
        "ebay_price": "Vérifiez le prix et la disponibilité actuels directement sur eBay.",
        "shopee_price": "Vérifiez le prix et la disponibilité actuels directement sur Shopee.",
        "mercadolivre_price": "Vérifiez le prix et la disponibilité actuels directement sur Mercado Livre.",
        "amazon_disclosure": "Publicité | Lien affilié Amazon : je peux percevoir une commission sur les achats éligibles.",
        "ebay_disclosure": "Publicité | Lien affilié eBay : je peux percevoir une commission sur les achats éligibles.",
        "shopee_disclosure": "Publicité | Lien affilié Shopee : je peux percevoir une commission sur les achats éligibles.",
        "mercadolivre_disclosure": "Publicité | Lien affilié Mercado Livre : je peux percevoir une commission sur les achats éligibles.",
        "tags": "#BonsPlans #Trouvailles",
        "tiktok_reminder": "Avant de publier, activez la mention de contenu commercial applicable sur TikTok.",
        "ebay_messaging_warning": "N'utilisez pas les formats de messagerie eBay sans autorisation écrite distincte de l'EPN pour la messagerie.",
    },
    "it": {
        "intro": "Guarda questa offerta:",
        "whatsapp_cta": "Scopri l'offerta",
        "whatsapp_amazon_cta": "Scopri su Amazon",
        "whatsapp_ebay_cta": "Scopri su eBay",
        "whatsapp_shopee_cta": "Scopri su Shopee",
        "whatsapp_mercadolivre_cta": "Scopri su Mercado Livre",
        "instagram_cta": "Link all'offerta nella bio.",
        "tiktok_cta": "Trovi l'offerta tramite il link del profilo.",
        "amazon_price": "Verifica prezzo e disponibilità aggiornati direttamente su Amazon.",
        "ebay_price": "Verifica prezzo e disponibilità aggiornati direttamente su eBay.",
        "shopee_price": "Verifica prezzo e disponibilità aggiornati direttamente su Shopee.",
        "mercadolivre_price": "Verifica prezzo e disponibilità aggiornati direttamente su Mercado Livre.",
        "amazon_disclosure": "Pubblicità | Link affiliato Amazon: potrei ricevere una commissione sugli acquisti idonei.",
        "ebay_disclosure": "Pubblicità | Link affiliato eBay: potrei ricevere una commissione sugli acquisti idonei.",
        "shopee_disclosure": "Pubblicità | Link affiliato Shopee: potrei ricevere una commissione sugli acquisti idonei.",
        "mercadolivre_disclosure": "Pubblicità | Link affiliato Mercado Livre: potrei ricevere una commissione sugli acquisti idonei.",
        "tags": "#Offerte #Occasioni",
        "tiktok_reminder": "Prima di pubblicare, attiva la dichiarazione di contenuto commerciale applicabile su TikTok.",
        "ebay_messaging_warning": "Non usare i formati di messaggistica eBay senza un'approvazione EPN scritta e specifica per la messaggistica.",
    },
    "es": {
        "intro": "Mira esta oferta:",
        "whatsapp_cta": "Ver la oferta",
        "whatsapp_amazon_cta": "Ver en Amazon",
        "whatsapp_ebay_cta": "Ver en eBay",
        "whatsapp_shopee_cta": "Ver en Shopee",
        "whatsapp_mercadolivre_cta": "Ver en Mercado Livre",
        "instagram_cta": "Enlace a la oferta en la bio.",
        "tiktok_cta": "Encuentra la oferta en el enlace del perfil.",
        "amazon_price": "Consulta el precio y la disponibilidad actuales directamente en Amazon.",
        "ebay_price": "Consulta el precio y la disponibilidad actuales directamente en eBay.",
        "shopee_price": "Consulta el precio y la disponibilidad actuales directamente en Shopee.",
        "mercadolivre_price": "Consulta el precio y la disponibilidad actuales directamente en Mercado Livre.",
        "amazon_disclosure": "Publicidad | Enlace de afiliado de Amazon: puedo recibir una comisión por compras que cumplan los requisitos.",
        "ebay_disclosure": "Publicidad | Enlace de afiliado de eBay: puedo recibir una comisión por compras que cumplan los requisitos.",
        "shopee_disclosure": "Publicidad | Enlace de afiliado de Shopee: puedo recibir una comisión por compras que cumplan los requisitos.",
        "mercadolivre_disclosure": "Publicidad | Enlace de afiliado de Mercado Livre: puedo recibir una comisión por compras que cumplan los requisitos.",
        "tags": "#Ofertas #Hallazgos",
        "tiktok_reminder": "Antes de publicar, activa la divulgación de contenido comercial aplicable en TikTok.",
        "ebay_messaging_warning": "No uses formatos de mensajería de eBay sin una aprobación escrita y específica de EPN para mensajería.",
    },
}


class MarketContextError(ValueError):
    """Raised when the target market, language, program, and link are inconsistent."""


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


def market_name(country_code: Any) -> str:
    return MARKETS.get(_text(country_code).upper(), {}).get("name", "Mercado não configurado")


def default_language(country_code: Any) -> str:
    return MARKETS.get(_text(country_code).upper(), {}).get("default_language", "")


def market_route_changed(previous: Any, current: Any) -> bool:
    """Detect edits that make an earlier human market confirmation stale."""
    def value(row: Any, field: str) -> str:
        raw = row.get(field, "")
        try:
            if raw != raw:  # NaN/NA
                return ""
        except (TypeError, ValueError):
            return ""
        return str(raw or "").strip()

    return any(
        value(previous, field) != value(current, field)
        for field in ("link", "market_country", "ad_language")
    )


def infer_market_country(link: Any) -> str:
    """Infer country only from an explicit marketplace hostname; never resolve short links."""
    if not isinstance(link, str):
        return ""
    try:
        host = (urlsplit(link).hostname or "").casefold().rstrip(".")
    except ValueError:
        return ""
    program = affiliate_program(link)
    if program not in {"amazon", "ebay", "shopee", "mercadolivre"}:
        return ""
    for domain, code in DIRECT_DOMAIN_COUNTRIES.items():
        if host == domain or host.endswith("." + domain):
            prefix = "mercadolivre." if program == "mercadolivre" else program + "."
            if domain.startswith(prefix):
                return code
    return ""


def validate_market_context(row: Any, language_code: str | None = None) -> list[str]:
    """Return blockers; direct marketplace-country conflicts can never be overridden."""
    country = _text(row.get("market_country", "")).upper()
    language = _text(language_code) or _text(row.get("ad_language", ""))
    link = row.get("link", "")
    errors: list[str] = []
    if country not in MARKETS:
        errors.append("Escolha um país de destino entre os mercados configurados.")
    if language not in LANGUAGES:
        errors.append("Escolha um idioma de anúncio suportado.")
    if not is_valid_affiliate_link(link):
        errors.append("O destino precisa ser um link afiliado Amazon, EPN, Shopee ou Mercado Livre válido.")
    if country in MARKETS and is_valid_affiliate_link(link):
        inferred = infer_market_country(link)
        if inferred and inferred != country:
            errors.append(
                f"O domínio do link indica {market_name(inferred)}, mas o país selecionado é {market_name(country)}. Use o link afiliado do país escolhido."
            )
        if not inferred and not explicit_true(row.get("market_reviewed", False)):
            errors.append(
                "O link curto/redirecionado não revela o país. Confirme manualmente que destino, programa e atribuição correspondem ao mercado escolhido."
            )
    if country in MARKETS and language in LANGUAGES:
        if not explicit_true(row.get("market_reviewed", False)):
            errors.append(
                "Revise e confirme a combinação de país de destino, idioma do anúncio, programa e link afiliado."
            )
    return list(dict.fromkeys(errors))


def build_localized_market_copies(row: Any, language_code: str | None = None) -> dict[str, str]:
    """Create manual drafts in a selected language without changing the affiliate URL."""
    errors = validate_market_context(row, language_code)
    if errors:
        raise MarketContextError(" ".join(errors))

    country = _text(row.get("market_country", "")).upper()
    language = _text(language_code) or _text(row.get("ad_language", ""))
    program = affiliate_program(row.get("link"))
    name = _text(row.get("nome", ""))
    try:
        callout = get_custom_callout(row)
    except ValueError as exc:
        raise MarketContextError(str(exc)) from None
    short_name = name if len(name) <= 72 else name[:71].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…"
    if len(short_name) < 36:
        short_name = name[:71].rstrip(" ,;:-") + "…" if len(name) > 72 else name
    link = _text(row.get("link", ""))
    if not name:
        raise MarketContextError("Preencha o nome revisado do produto antes de gerar o anúncio.")
    if program == "amazon" and contains_amazon_price_claim(name):
        raise MarketContextError(
            "Não inclua preço estático no título Amazon; consulte preço e disponibilidade na loja."
        )
    if program == "amazon" and LANGUAGES[language]["base"] == "pt" and contains_amazon_price_claim(callout):
        raise MarketContextError(
            "Não inclua preço estático na chamada Amazon; consulte preço e disponibilidade na loja."
        )

    strings = _COPY[LANGUAGES[language]["base"]]
    price_key = f"{program}_price"
    disclosure_key = f"{program}_disclosure"
    price_note = strings[price_key]
    disclosure = strings[disclosure_key]
    whatsapp_warning = ""

    whatsapp_cta_key = f"whatsapp_{program}_cta"
    whatsapp = "\n\n".join([
        strings["intro"],
        *([callout] if callout and LANGUAGES[language]["base"] == "pt" else []),
        short_name,
        price_note,
        f"{strings[whatsapp_cta_key]}: {link}",
        disclosure,
    ])
    if program == "ebay" and not explicit_true(row.get("epn_promocao_aprovada", False)):
        raise MarketContextError("O conteúdo EPN exige a aprovação escrita aplicável antes de gerar o anúncio.")
    if program == "ebay" and not explicit_true(row.get("epn_mensageria_aprovada", False)):
        whatsapp = ""
        whatsapp_warning = strings["ebay_messaging_warning"]

    instagram = "\n\n".join([
        strings["intro"],
        *([callout] if callout and LANGUAGES[language]["base"] == "pt" else []),
        short_name,
        price_note,
        strings["instagram_cta"],
        disclosure,
        strings["tags"],
    ])
    tiktok = "\n\n".join([
        strings["intro"],
        *([callout] if callout and LANGUAGES[language]["base"] == "pt" else []),
        short_name,
        price_note,
        strings["tiktok_cta"],
        disclosure,
        strings["tags"],
    ])
    pinterest_description = "\n\n".join([
        *([callout] if callout and LANGUAGES[language]["base"] == "pt" else []),
        name,
        price_note,
        disclosure,
    ])
    telegram = "\n\n".join([
        strings["intro"],
        *([callout] if callout and LANGUAGES[language]["base"] == "pt" else []),
        short_name,
        price_note,
        disclosure,
        link,
    ])
    return {
        "country_code": country,
        "country_name": market_name(country),
        "ad_language": language,
        "language_name": LANGUAGES[language]["label"],
        "program": program,
        "affiliate_link": link,
        "pinterest_title": name[:100],
        "pinterest_description": pinterest_description,
        "pinterest_link": link,
        "telegram": telegram,
        "whatsapp": whatsapp,
        "whatsapp_warning": whatsapp_warning,
        "instagram": instagram,
        "instagram_bio_link": link,
        "tiktok": tiktok,
        "tiktok_profile_link": link,
        "disclosure": disclosure,
        "hashtags": strings["tags"],
        "tiktok_disclosure_reminder": strings["tiktok_reminder"],
    }
