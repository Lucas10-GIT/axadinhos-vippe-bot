import pandas as pd
import pytest

from suggestion_engine import (
    PERFORMANCE_TEMPLATE_COLUMNS,
    TREND_TEMPLATE_COLUMNS,
    SuggestionDataError,
    normalize_performance_report,
    normalize_trend_report,
    rank_opportunities,
    read_uploaded_report,
    sort_ranked_opportunities,
    template_csv,
)


def trend_rows():
    return pd.DataFrame([
        {
            "mes": "2026-12",
            "plataforma": "TikTok Shop",
            "produto": "Organizador Acrílico",
            "categoria": "Casa",
            "preco_brl": 39.9,
            "vendas_30d": 100,
            "crescimento_pct": 25,
            "ofertas_concorrentes": 12,
            "fonte": "Relatório permitido",
            "url_fonte": "https://example.com/trend/1",
        },
        {
            "mes": "2026-12",
            "plataforma": "TikTok Shop",
            "produto": "Garrafa Térmica",
            "categoria": "Casa",
            "preco_brl": 49.9,
            "vendas_30d": 70,
            "crescimento_pct": 10,
            "ofertas_concorrentes": 4,
            "fonte": "Relatório permitido",
            "url_fonte": "https://example.com/trend/2",
        },
    ])


def test_normalize_trends_supports_only_selected_platforms_and_deduplicates():
    raw = pd.concat([
        trend_rows(),
        pd.DataFrame([{
            "mes": "2026-12",
            "plataforma": "Mercado Livre",
            "produto": "Produto fora do escopo",
            "vendas_30d": 9,
        }]),
        pd.DataFrame([{
            "mes": "2026-12",
            "plataforma": "Amazon",
            "produto": "Item duplicado",
            "vendas_30d": 10,
        }]),
        pd.DataFrame([{
            "mes": "2026-12",
            "plataforma": "Amazon",
            "produto": "Item duplicado",
            "vendas_30d": 14,
        }]),
    ], ignore_index=True)

    normalized, warnings = normalize_trend_report(raw)

    assert set(normalized["plataforma"]) == {"TikTok Shop", "Amazon"}
    duplicate = normalized.loc[normalized["produto"].eq("Item duplicado")].iloc[0]
    assert duplicate["vendas_30d"] == 14
    assert any("linha(s) ignorada(s)" in warning for warning in warnings)
    assert any("duplicada(s) removida(s)" in warning for warning in warnings)


def test_trend_report_rejects_missing_columns_and_invalid_sales():
    with pytest.raises(SuggestionDataError, match="colunas obrigatórias"):
        normalize_trend_report(pd.DataFrame({"produto": ["x"]}))
    with pytest.raises(SuggestionDataError, match="vendas_30d"):
        normalize_trend_report(pd.DataFrame([{
            "mes": "2026-12",
            "plataforma": "Amazon",
            "produto": "Item",
            "vendas_30d": "sem dado",
        }]))


def test_normalize_performance_aggregates_monthly_lines_and_rejects_negative_metrics():
    raw = pd.DataFrame([
        {"mes": "2026-12", "plataforma": "Amazon Associados", "produto": "Café moído", "cliques": 8, "pedidos": 1, "comissao_brl": 3.5},
        {"mes": "2026-12", "plataforma": "Amazon", "produto": "Cafe moido", "cliques": 5, "pedidos": 1, "comissao_brl": 2.0},
        {"mes": "2026-12", "plataforma": "Shopee", "produto": "Item", "cliques": -1, "pedidos": 0, "comissao_brl": 0},
    ])

    normalized, warnings = normalize_performance_report(raw)

    assert len(normalized) == 1
    assert normalized.iloc[0]["cliques"] == 13
    assert normalized.iloc[0]["pedidos"] == 2
    assert normalized.iloc[0]["comissao_brl"] == 5.5
    assert warnings and "linha(s) de desempenho ignorada(s)" in warnings[0]


def test_numeric_fields_accept_brazilian_currency_and_percent_formatting():
    raw_trends = pd.DataFrame([{
        "mes": "2026-12",
        "plataforma": "Amazon",
        "produto": "Item",
        "vendas_30d": "1.200",
        "crescimento_pct": "12,5%",
    }])
    raw_performance = pd.DataFrame([{
        "mes": "2026-12",
        "plataforma": "Amazon",
        "produto": "Item",
        "cliques": "25",
        "pedidos": "2",
        "comissao_brl": "R$ 1.234,56",
    }])

    trends, _ = normalize_trend_report(raw_trends)
    performance, _ = normalize_performance_report(raw_performance)

    assert trends.iloc[0]["vendas_30d"] == 1200
    assert trends.iloc[0]["crescimento_pct"] == 12.5
    assert performance.iloc[0]["comissao_brl"] == 1234.56


def test_excel_date_value_normalizes_to_month():
    raw = pd.DataFrame([{
        "mes": pd.Timestamp("2026-12-01"),
        "plataforma": "Amazon",
        "produto": "Item",
        "vendas_30d": 12,
    }])

    normalized, _ = normalize_trend_report(raw)

    assert normalized.iloc[0]["mes"] == "2026-12"


def test_rank_joins_exact_normalized_product_month_platform_and_calculates_conversion():
    trends, _ = normalize_trend_report(trend_rows())
    performance_raw = pd.DataFrame([
        {"mes": "2026-12", "plataforma": "tiktok", "produto": "organizador acrilico", "cliques": 40, "pedidos": 4, "comissao_brl": 20},
        {"mes": "2026-11", "plataforma": "TikTok Shop", "produto": "Garrafa Térmica", "cliques": 100, "pedidos": 20, "comissao_brl": 80},
        {"mes": "2026-12", "plataforma": "Shopee", "produto": "Organizador Acrílico", "cliques": 99, "pedidos": 9, "comissao_brl": 40},
    ])
    performance, _ = normalize_performance_report(performance_raw)

    ranked = rank_opportunities(trends, performance, month="2026-12", limit=10)
    organizer = ranked.loc[ranked["produto"].eq("Organizador Acrílico")].iloc[0]
    bottle = ranked.loc[ranked["produto"].eq("Garrafa Térmica")].iloc[0]

    assert organizer["dados_afiliado_mes"]
    assert organizer["cliques"] == 40
    assert organizer["pedidos"] == 4
    assert organizer["conversao_pct"] == 10
    assert organizer["comissao_por_clique"] == 0.5
    assert organizer["indice_afiliado"] == 50
    assert bottle["cliques"] == 0
    assert bottle["confianca"] == "Sem correspondência no relatório de afiliados"


def test_own_monthly_results_can_change_the_opportunity_order():
    raw_trends = pd.DataFrame([
        {"mes": "2026-12", "plataforma": "Amazon", "produto": "Tendência maior", "vendas_30d": 100, "crescimento_pct": 10, "ofertas_concorrentes": 8},
        {"mes": "2026-12", "plataforma": "Amazon", "produto": "Converte melhor", "vendas_30d": 80, "crescimento_pct": 10, "ofertas_concorrentes": 8},
        {"mes": "2026-12", "plataforma": "Amazon", "produto": "Terceiro item", "vendas_30d": 0, "crescimento_pct": 10, "ofertas_concorrentes": 8},
    ])
    trends, _ = normalize_trend_report(raw_trends)
    raw_performance = pd.DataFrame([
        {"mes": "2026-12", "plataforma": "Amazon", "produto": "Tendência maior", "cliques": 10, "pedidos": 0, "comissao_brl": 0},
        {"mes": "2026-12", "plataforma": "Amazon", "produto": "Converte melhor", "cliques": 10, "pedidos": 10, "comissao_brl": 100},
        {"mes": "2026-12", "plataforma": "Amazon", "produto": "Terceiro item", "cliques": 10, "pedidos": 5, "comissao_brl": 50},
    ])
    performance, _ = normalize_performance_report(raw_performance)

    ranked = rank_opportunities(trends, performance, month="2026-12")

    assert ranked.iloc[0]["produto"] == "Converte melhor"
    assert ranked.loc[ranked["produto"].eq("Converte melhor"), "indice_tendencia"].iloc[0] < ranked.loc[
        ranked["produto"].eq("Tendência maior"), "indice_tendencia"
    ].iloc[0]
    assert ranked.loc[ranked["produto"].eq("Converte melhor"), "indice_oportunidade"].iloc[0] > ranked.loc[
        ranked["produto"].eq("Tendência maior"), "indice_oportunidade"
    ].iloc[0]


def test_ranked_opportunities_can_prioritize_trend_or_own_affiliate_results():
    trends, _ = normalize_trend_report(trend_rows())
    performance_raw = pd.DataFrame([
        {"mes": "2026-12", "plataforma": "TikTok Shop", "produto": "Organizador Acrílico", "cliques": 20, "pedidos": 0, "comissao_brl": 0},
        {"mes": "2026-12", "plataforma": "TikTok Shop", "produto": "Garrafa Térmica", "cliques": 20, "pedidos": 10, "comissao_brl": 50},
    ])
    performance, _ = normalize_performance_report(performance_raw)
    all_ranked = rank_opportunities(trends, performance, month="2026-12", limit=10)

    by_trend = sort_ranked_opportunities(all_ranked, mode="trend", limit=10)
    by_affiliate = sort_ranked_opportunities(all_ranked, mode="affiliate", limit=10)

    assert by_trend.iloc[0]["produto"] == "Organizador Acrílico"
    assert by_affiliate.iloc[0]["produto"] == "Garrafa Térmica"
    assert len(sort_ranked_opportunities(all_ranked, mode="combined", limit=1)) == 1
    with pytest.raises(SuggestionDataError, match="ordenação"):
        sort_ranked_opportunities(all_ranked, mode="unknown")


def test_lower_competition_is_a_positive_trend_signal_and_limit_is_ten():
    raw = pd.DataFrame([
        {"mes": "2026-12", "plataforma": "Shopee", "produto": "Menos ofertas", "vendas_30d": 50, "crescimento_pct": 5, "ofertas_concorrentes": 2},
        {"mes": "2026-12", "plataforma": "Shopee", "produto": "Mais ofertas", "vendas_30d": 50, "crescimento_pct": 5, "ofertas_concorrentes": 20},
    ])
    trends, _ = normalize_trend_report(raw)
    ranked = rank_opportunities(trends, month="2026-12", limit=10)

    assert ranked.iloc[0]["produto"] == "Menos ofertas"
    assert ranked.iloc[0]["indice_tendencia"] > ranked.iloc[1]["indice_tendencia"]
    assert len(rank_opportunities(pd.concat([trends] * 8, ignore_index=True), month="2026-12", limit=10)) == 10


def test_template_files_contain_headers_only_and_csv_uploads_are_read():
    trend_template = pd.read_csv(pd.io.common.BytesIO(template_csv(TREND_TEMPLATE_COLUMNS)))
    performance_template = pd.read_csv(pd.io.common.BytesIO(template_csv(PERFORMANCE_TEMPLATE_COLUMNS)))
    uploaded = read_uploaded_report(trend_rows().to_csv(index=False).encode("utf-8"), "trend.csv")

    assert trend_template.empty
    assert performance_template.empty
    assert tuple(trend_template.columns) == TREND_TEMPLATE_COLUMNS
    assert tuple(performance_template.columns) == PERFORMANCE_TEMPLATE_COLUMNS
    assert len(uploaded) == 2
    with pytest.raises(SuggestionDataError, match="CSV ou Excel"):
        read_uploaded_report(b"x", "report.json")
