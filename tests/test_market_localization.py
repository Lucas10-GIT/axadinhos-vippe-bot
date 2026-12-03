import pytest

from market_localization import (
    LANGUAGES,
    MARKETS,
    MarketContextError,
    build_localized_market_copies,
    infer_market_country,
    market_route_changed,
    validate_market_context,
)

DE_ROW = {
    "nome": "Küchen Organizer",
    "preco": "29,99 €",
    "link": "https://www.amazon.de/dp/B000000000?tag=axadinhos-21",
    "market_country": "DE",
    "ad_language": "de-DE",
    "market_reviewed": True,
}


def test_initial_market_catalog_has_germany_and_six_configurable_markets():
    assert set(MARKETS) == {"DE", "BR", "US", "UK", "FR", "IT", "ES"}
    assert len(LANGUAGES) == 7
    assert MARKETS["DE"]["default_language"] == "de-DE"


def test_germany_draft_localizes_copy_keeps_catalog_title_and_original_affiliate_link():
    copies = build_localized_market_copies(DE_ROW)
    assert copies["country_code"] == "DE"
    assert copies["ad_language"] == "de-DE"
    assert copies["program"] == "amazon"
    assert copies["pinterest_title"] == DE_ROW["nome"]
    assert "Werbung" in copies["pinterest_description"]
    assert "Preis und Verfügbarkeit" in copies["pinterest_description"]
    assert "29,99 €" not in copies["pinterest_description"]
    assert copies["pinterest_link"] == DE_ROW["link"]
    assert DE_ROW["link"] in copies["whatsapp"]
    assert "bei Amazon" in copies["whatsapp"]
    assert "in der Bio" in copies["instagram"]
    assert "TikTok" in copies["tiktok_disclosure_reminder"]


def test_direct_market_conflict_cannot_be_overridden_by_review_checkbox():
    conflicting = {
        **DE_ROW,
        "link": "https://www.amazon.com.br/dp/B000000000?tag=axadinhos-20",
        "market_reviewed": True,
    }
    errors = validate_market_context(conflicting)
    assert any("indica Brasil" in error for error in errors)
    with pytest.raises(MarketContextError, match="indica Brasil"):
        build_localized_market_copies(conflicting)


def test_known_but_unconfigured_market_domain_cannot_be_treated_as_opaque():
    canadian_link = "https://www.amazon.ca/dp/B000000000?tag=axadinhos-20"
    assert infer_market_country(canadian_link) == "CA"
    conflicting = {
        **DE_ROW,
        "link": canadian_link,
        "market_reviewed": True,
    }
    assert any("Mercado não configurado" in error for error in validate_market_context(conflicting))


def test_opaque_short_link_requires_manual_confirmation_and_is_never_resolved():
    opaque = {
        **DE_ROW,
        "link": "https://amzn.to/abc123",
        "market_reviewed": False,
    }
    assert infer_market_country(opaque["link"]) == ""
    assert any("não revela o país" in error for error in validate_market_context(opaque))
    with pytest.raises(MarketContextError, match="não revela o país"):
        build_localized_market_copies(opaque)

    reviewed = {**opaque, "market_reviewed": True}
    copies = build_localized_market_copies(reviewed)
    assert copies["affiliate_link"] == opaque["link"]


def test_market_confirmation_is_required_even_when_direct_domain_identifies_country():
    unreviewed = {**DE_ROW, "market_reviewed": False}
    assert any("Revise e confirme" in error for error in validate_market_context(unreviewed))
    with pytest.raises(MarketContextError, match="Revise e confirme"):
        build_localized_market_copies(unreviewed)


@pytest.mark.parametrize(
    "changed_field,changed_value",
    [
        ("link", "https://www.amazon.de/dp/B000000001?tag=axadinhos-21"),
        ("market_country", "FR"),
        ("ad_language", "en-US"),
    ],
)
def test_route_edit_invalidates_a_previous_confirmation(changed_field, changed_value):
    changed = {**DE_ROW, changed_field: changed_value}
    assert market_route_changed(DE_ROW, changed) is True
    assert market_route_changed(DE_ROW, dict(DE_ROW)) is False


def test_country_and_ad_language_are_independent_but_each_must_be_supported():
    english_ad_for_germany = {**DE_ROW, "ad_language": "en-US"}
    copies = build_localized_market_copies(english_ad_for_germany)
    assert copies["country_code"] == "DE"
    assert copies["ad_language"] == "en-US"
    assert "Take a look at this find" in copies["instagram"]

    unsupported = {**DE_ROW, "ad_language": "nl-NL"}
    assert any("idioma" in error for error in validate_market_context(unsupported))


def test_nan_product_name_is_not_treated_as_a_valid_title():
    with pytest.raises(MarketContextError, match="nome revisado"):
        build_localized_market_copies({**DE_ROW, "nome": float("nan")})


def test_ebay_program_requires_its_own_market_and_manual_approvals():
    ebay = {
        **DE_ROW,
        "link": "https://www.ebay.de/itm/123?campid=1234567890",
        "epn_promocao_aprovada": True,
        "epn_mensageria_aprovada": False,
    }
    copies = build_localized_market_copies(ebay)
    assert copies["program"] == "ebay"
    assert "eBay-Affiliate-Link" in copies["disclosure"]
    assert copies["whatsapp"] == ""
    assert "EPN-Genehmigung" in copies["whatsapp_warning"]

    no_approval = {**ebay, "epn_promocao_aprovada": False}
    with pytest.raises(MarketContextError, match="EPN"):
        build_localized_market_copies(no_approval)


@pytest.mark.parametrize(
    "program,link,expected_phrase",
    [
        (
            "shopee",
            "https://s.shopee.com.br/7failwkLxN",
            "Link de afiliado Shopee",
        ),
        (
            "mercadolivre",
            "https://meli.la/2b4zSqK",
            "Link de afiliado Mercado Livre",
        ),
    ],
)
def test_brazilian_marketplace_links_generate_localized_disclosures_without_rewriting_url(
    program, link, expected_phrase
):
    row = {
        "nome": "Produto de teste",
        "preco": "R$ 50,00",
        "link": link,
        "market_country": "BR",
        "ad_language": "pt-BR",
        "market_reviewed": True,
    }
    copies = build_localized_market_copies(row)

    assert copies["program"] == program
    assert copies["affiliate_link"] == link
    assert copies["pinterest_link"] == link
    assert expected_phrase in copies["disclosure"]
    assert "R$ 50,00" not in copies["pinterest_description"]
    assert link in copies["telegram"]


def test_direct_shopee_and_mercado_livre_domains_infer_brazil():
    assert infer_market_country("https://s.shopee.com.br/path") == "BR"
    assert infer_market_country("https://produto.mercadolivre.com.br/MLB-123") == "BR"
