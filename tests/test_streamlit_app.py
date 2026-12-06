from pathlib import Path

import pandas as pd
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
    assert any(button.label == "Limpar busca" for button in app.button)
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


def test_suggestions_render_only_distinct_web_product_names_without_live_search():
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    app.session_state["web_trend_search_results"] = [{
        "platform": "Amazon",
        "query": "consulta simulada",
        "answer": "Resumo de teste que não deve aparecer.",
        "sources": [{
            "title": "Escova Secadora 3 em 1",
            "url": "https://example.com/trends",
            "snippet": "Trecho que não deve aparecer.",
            "published_date": "2026-12-05",
        }, {
            "title": "  escova secadora 3 em 1  ",
            "url": "https://example.com/trends-2",
            "snippet": "Trecho duplicado.",
            "published_date": "2026-12-04",
        }, {
            "title": "Liquidificador Turbo",
            "url": "https://example.com/trends-3",
            "snippet": "Outro trecho que não deve aparecer.",
            "published_date": "2026-12-03",
        }, {
            "title": "Organização para Casa",
            "url": "https://example.com/trends-4",
            "snippet": "Resumo adicional que não deve aparecer.",
            "published_date": "2026-12-02",
        }],
        "searched_at": "2026-12-06T13:00:00+00:00",
    }]
    app.session_state["web_trend_search_errors"] = []
    app.session_state["web_trend_search_meta"] = {
        "platforms": ["Amazon"],
        "period": "Última semana",
        "keywords": "teste",
        "searched_at": "2026-12-06T13:00:00+00:00",
    }

    app.run()

    assert not app.exception
    rendered_text = "\n".join(str(item.value) for item in app.get("text"))
    assert rendered_text.count("Escova Secadora 3 em 1") == 1
    assert "Liquidificador Turbo" in rendered_text
    assert "Resumo de teste" not in rendered_text
    assert "Trecho que não deve aparecer" not in rendered_text
    assert "2026-12-05" not in rendered_text
    assert not app.get("link_button")
    assert any(button.label == "Limpar busca" for button in app.button)

    product_filter = next(
        widget for widget in app.text_input
        if widget.label == "Filtrar nomes de produtos encontrados"
    )
    product_filter.set_value("organizacao")
    app.run()

    assert not app.exception
    filtered_text = "\n".join(str(item.value) for item in app.get("text"))
    assert "Organização para Casa" in filtered_text
    assert "Escova Secadora 3 em 1" not in filtered_text
    assert "Liquidificador Turbo" not in filtered_text
    assert "Resumo adicional" not in filtered_text


def test_marketplace_filter_applies_before_selecting_monthly_top_ten():
    rows = [
        {
            "mes": "2026-12",
            "plataforma": "TikTok Shop",
            "produto": f"Item {index:02d}",
            "vendas_30d": index,
        }
        for index in range(20)
    ]
    rows.append({
        "mes": "2026-12",
        "plataforma": "Amazon",
        "produto": "Produto alvo",
        "vendas_30d": 0,
    })
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    app.file_uploader[0].upload(
        "trends.csv",
        pd.DataFrame(rows).to_csv(index=False).encode("utf-8"),
        "text/csv",
    )
    app.run()

    marketplace = next(widget for widget in app.selectbox if widget.label == "Marketplace")
    assert "Amazon" in marketplace.options
    marketplace.select("Amazon")
    app.run()

    ranked_table = next(
        widget.value
        for widget in app.dataframe
        if "Índice comparativo" in widget.value.columns
    )
    assert not app.exception
    assert ranked_table["Produto"].tolist() == ["Produto alvo"]
