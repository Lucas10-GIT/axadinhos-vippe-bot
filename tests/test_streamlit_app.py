from pathlib import Path

from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).resolve().parents[1] / "streamlit_app.py"


def test_app_renders_and_imports_supported_programs_as_inactive_manual_drafts():
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    assert not app.exception
    assert [tab.label for tab in app.tabs] == [
        "📊 Painel",
        "🛠️ Agente",
        "🔎 Sugestões",
        "📋 Produtos",
        "🌍 Mercados",
        "📢 Anúncios",
        "📣 Canais",
    ]
    assert any(button.label == "🔎 Buscar tendências atuais na web" for button in app.button)
    assert any("tavily_api_key" in warning.value for warning in app.warning)

    app.text_area[0].set_value(
        "https://amzn.to/test123\n"
        "https://ebay.us/test456\n"
        "https://s.shopee.com.br/7failwkLxN\n"
        "https://meli.la/2b4zSqK"
    )
    app.form_submit_button[0].click()
    app.run()

    assert not app.exception
    assert any("4 produto(s) adicionado(s)" in item.value for item in app.success)
    catalog = app.data_editor[0].value
    assert catalog["programa"].tolist() == [
        "Amazon Associados",
        "eBay Partner Network",
        "Shopee Afiliados",
        "Mercado Livre Afiliados",
    ]
    assert catalog["ativo"].tolist() == [False] * 4
    assert catalog["aprovado_publicacao"].tolist() == [False] * 4
    assert not {"market_reviewed", "imagem_autorizada", "epn_promocao_aprovada", "epn_mensageria_aprovada"}.intersection(catalog.columns)
    assert catalog["market_country"].tolist() == ["", "", "BR", ""]
    assert catalog["ad_language"].tolist() == ["", "", "pt-BR", ""]

    app.selectbox[0].select("Shopee")
    app.run()
    assert app.data_editor[0].value["programa"].tolist() == ["Shopee Afiliados"]
    assert len(app.session_state["products_working_df"]) == 4

    app.selectbox[0].select("Amazon")
    app.run()
    assert app.data_editor[0].value["programa"].tolist() == ["Amazon Associados"]
    assert len(app.session_state["products_working_df"]) == 4
