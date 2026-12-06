import base64
import hashlib
import io
from datetime import datetime, timezone

import pandas as pd
import requests
import streamlit as st
from dashboard_metrics import (
    CATALOG_SEGMENTS,
    build_attention_items,
    build_category_performance,
    build_dashboard_kpis,
    build_top_products,
    filter_product_catalog,
)
from offer_copy import MAX_CALLOUT_CHARS
from product_importer import MAX_LINKS_PER_BATCH, import_product_links
from affiliate_links import affiliate_program, affiliate_program_label
from market_localization import (
    LANGUAGES,
    MARKETS,
    build_localized_market_copies,
    default_language,
    infer_market_country,
    validate_market_context,
)
from publisher import (
    _redact as redact_secrets,
    enabled_channels,
    is_due,
    main as publish_offer,
    parse_bool,
    publication_content_changed,
    publication_cooldown_until,
    rank_candidates,
    score,
)
from pinterest_publisher import PinterestPublisherError, build_pin_payload
from telegram_publisher import TelegramPublisherError, build_telegram_payload
from social_copy import SocialCopyError, build_manual_copies
from spreadsheet_exports import build_exports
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
from maintenance_agent import diagnose_catalog, repair_catalog_frame
from web_trend_search import SUPPORTED_PLATFORMS, WebTrendSearchError, search_current_trends
from whatsapp_webhook import (
    WhatsAppDraftWebhookError,
    send_whatsapp_draft_webhook,
    verify_whatsapp_webhook_admin_pin,
)

OWNER = "Lucas10-GIT"
REPO = "axadinhos-vippe-bot"
BRANCH = "main"
DATA_PATH = "data/products.csv"
PROGRAM_OPTIONS = {
    "Todos os programas": "",
    "Amazon": "amazon",
    "eBay": "ebay",
    "Shopee": "shopee",
    "Mercado Livre": "mercadolivre",
}

COLS = [
    "id", "programa", "market_country", "ad_language",
    "nome", "preco", "link", "imagem_url", "categoria", "chamada", "comissao",
    "ativo", "aprovado_publicacao", "status_publicacao", "frequencia_dias",
    "cliques", "pedidos", "comissao_estimada", "ultima_publicacao",
    "proxima_publicacao", "ultima_tentativa", "telegram_status", "telegram_message_id",
    "pinterest_status", "pinterest_pin_id",
]

st.set_page_config(page_title="Axadinhos Vippe", page_icon="👑", layout="wide")


def secret(name, default=""):
    try:
        return st.secrets.get(name, default)
    except Exception:
        return default


def clean(df):
    df = df.copy()
    defaults = {
        "id": "", "programa": "", "nome": "", "preco": "", "link": "", "imagem_url": "",
        "market_country": "", "ad_language": "",
        "categoria": "", "chamada": "", "comissao": 0, "ativo": False,
        "aprovado_publicacao": False,
        "status_publicacao": "revisar", "frequencia_dias": 3,
        "cliques": 0, "pedidos": 0, "comissao_estimada": 0,
        "ultima_publicacao": "", "proxima_publicacao": "",
        "ultima_tentativa": "", "telegram_status": "pendente", "telegram_message_id": "",
        "pinterest_status": "pendente", "pinterest_pin_id": "",
    }
    for column, default in defaults.items():
        if column not in df.columns:
            df[column] = default
    df["programa"] = df["link"].fillna("").astype(str).map(
        lambda value: affiliate_program_label(value) if value.strip() else ""
    )
    df["market_country"] = df["market_country"].fillna("").astype(str).str.strip().str.upper()
    for index, row in df.iterrows():
        if not row["market_country"]:
            df.at[index, "market_country"] = infer_market_country(row.get("link", ""))
    df["ad_language"] = df["ad_language"].fillna("").astype(str).str.strip()
    for index, row in df.iterrows():
        if not row["ad_language"]:
            df.at[index, "ad_language"] = default_language(row.get("market_country", ""))
    df = df[COLS]
    for column in ["id", "cliques", "pedidos"]:
        df[column] = pd.to_numeric(df[column], errors="coerce").fillna(0).astype(int)
    used_ids = set()
    next_id = max(1, int(df["id"].max()) + 1 if len(df) else 1)
    for index in df.index:
        product_id = int(df.at[index, "id"])
        if product_id <= 0 or product_id in used_ids:
            while next_id in used_ids:
                next_id += 1
            product_id = next_id
            next_id += 1
            df.at[index, "id"] = product_id
        used_ids.add(product_id)
    for column in ["comissao", "comissao_estimada", "frequencia_dias"]:
        df[column] = pd.to_numeric(df[column], errors="coerce").fillna(0)
    df["frequencia_dias"] = df["frequencia_dias"].clip(1, 30).astype(int)
    df["ativo"] = df["ativo"].map(lambda value: parse_bool(value, default=True))
    df["aprovado_publicacao"] = df["aprovado_publicacao"].map(
        lambda value: parse_bool(value, default=False)
    )
    df["status_publicacao"] = df["status_publicacao"].fillna("pronto").astype(str).str.strip().str.casefold()
    df["chamada"] = df["chamada"].fillna("").astype(str)
    df["telegram_status"] = df["telegram_status"].fillna("pendente").astype(str).str.strip().str.casefold()
    df.loc[df["telegram_message_id"].fillna("").astype(str).str.strip().ne(""), "telegram_status"] = "enviado"
    df["pinterest_status"] = df["pinterest_status"].fillna("pendente").astype(str).str.strip().str.casefold()
    df.loc[df["pinterest_pin_id"].fillna("").astype(str).str.strip().ne(""), "pinterest_status"] = "enviado"
    no_channel_receipt = (
        df["status_publicacao"].eq("enviado")
        & df["telegram_message_id"].fillna("").astype(str).str.strip().eq("")
        & df["pinterest_pin_id"].fillna("").astype(str).str.strip().eq("")
    )
    df.loc[no_channel_receipt, "status_publicacao"] = "revisar"
    return df


def gh_headers(token):
    return {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def load():
    token = secret("github_token")
    if not token:
        return clean(pd.DataFrame(columns=COLS)), None, False
    url = f"https://api.github.com/repos/{OWNER}/{REPO}/contents/{DATA_PATH}?ref={BRANCH}"
    response = requests.get(url, headers=gh_headers(token), timeout=20)
    if response.status_code == 404:
        return pd.DataFrame(columns=COLS), None, True
    response.raise_for_status()
    payload = response.json()
    raw = base64.b64decode(payload["content"]).decode("utf-8-sig")
    return pd.read_csv(io.StringIO(raw)), payload["sha"], True


def save(df, sha):
    token = secret("github_token")
    if not token:
        return False, "Configure github_token nos Secrets."
    csv = clean(df).to_csv(index=False)
    content = base64.b64encode(csv.encode("utf-8")).decode("ascii")
    url = f"https://api.github.com/repos/{OWNER}/{REPO}/contents/{DATA_PATH}"
    body = {"message": "Atualiza base de produtos", "content": content, "branch": BRANCH}
    if sha:
        body["sha"] = sha
    response = requests.put(url, headers=gh_headers(token), json=body, timeout=30)
    if not response.ok:
        return False, response.text
    return True, "Base salva."


load_error = ""
try:
    df, sha, cloud = load()
    df, loaded_repairs = repair_catalog_frame(df)
    df = clean(df)
except Exception as exc:
    # Keep the interface usable when GitHub is temporarily unavailable. Never
    # print exception details because third-party errors can contain secrets.
    load_error = type(exc).__name__
    cached_frame = st.session_state.get("products_working_df")
    df = clean(cached_frame if isinstance(cached_frame, pd.DataFrame) else pd.DataFrame(columns=COLS))
    df, loaded_repairs = repair_catalog_frame(df)
    df = clean(df)
    sha = st.session_state.get("products_base_sha")
    cloud = bool(secret("github_token"))

# Keep edits/import drafts between Streamlit reruns, but reload if the GitHub
# blob SHA changes so a scheduled publisher cannot be overwritten by a stale UI.
if "products_base_sha" not in st.session_state:
    st.session_state["products_base_sha"] = sha
    st.session_state["products_working_df"] = df.copy()
    st.session_state["products_editor_version"] = 0
elif st.session_state["products_base_sha"] != sha:
    st.session_state["products_base_sha"] = sha
    st.session_state["products_working_df"] = df.copy()
    st.session_state["products_editor_version"] += 1
    st.session_state["products_remote_refresh"] = True

# Auto-repair only the in-memory working copy. Saving to GitHub remains an
# explicit user action in the Products tab.
working_df, working_repairs = repair_catalog_frame(st.session_state["products_working_df"])
if working_repairs:
    st.session_state["products_working_df"] = working_df
st.session_state["maintenance_auto_repairs"] = loaded_repairs + working_repairs
st.session_state["maintenance_load_error"] = load_error

st.title("👑 Axadinhos Vippe")
st.caption("Produtos, aprovação manual, conteúdo copiável e Pins do Pinterest")
if load_error:
    st.warning(
        f"Não foi possível atualizar o catálogo do GitHub ({load_error}). "
        "Mantivemos o rascunho desta sessão quando disponível; nada foi salvo remotamente."
    )
if st.session_state.pop("products_remote_refresh", False):
    st.warning("A base mudou no GitHub. Recarregamos os dados mais recentes para evitar sobrescrever atualizações.")
if not cloud:
    st.warning("A visualização está disponível, mas github_token precisa estar configurado para salvar produtos.")

panel, maintenance_tab, suggestions_tab, products, markets_tab, ads, channels_tab = st.tabs([
    "📊 Painel", "🛠️ Agente", "🔎 Sugestões", "📋 Produtos", "🌍 Mercados", "📢 Anúncios", "📣 Canais"
])

with panel:
    dashboard = build_dashboard_kpis(df)
    st.subheader("Visão geral")
    st.caption("Resumo do catálogo e do desempenho registrado. Os indicadores não publicam nem alteram produtos.")
    with st.container(border=True):
        product_col, approved_col, attention_col, commission_col = st.columns(4)
        product_col.metric("Produtos no catálogo", dashboard["products"])
        approved_col.metric("Ativos e aprovados", dashboard["active_approved"])
        attention_col.metric("Produtos com pendências", dashboard["attention"])
        commission_col.metric(
            "Comissão estimada",
            f"R$ {dashboard['commission']:.2f}".replace(".", ","),
        )

    with st.container(border=True):
        st.markdown("**Atividade registrada**")
        clicks_col, orders_col, telegram_col, pinterest_col = st.columns(4)
        clicks_col.metric("Cliques", dashboard["clicks"])
        orders_col.metric("Pedidos", dashboard["orders"])
        telegram_col.metric("Mensagens Telegram", dashboard.get("telegram_messages", 0))
        pinterest_col.metric("Pins Pinterest", dashboard["pinterest_pins"])

    attention_col, performance_col = st.columns([1, 1.25], gap="large")
    with attention_col:
        with st.container(border=True):
            st.subheader("Atenção agora")
            attention_items = build_attention_items(df, limit=6)
            if attention_items.empty:
                st.success("Nenhuma pendência de envio, aprovação, ativação ou dados incompletos.")
            else:
                st.dataframe(attention_items, width="stretch", hide_index=True)
                if dashboard["attention"] > len(attention_items):
                    st.caption(
                        f"Mostrando {len(attention_items)} de {dashboard['attention']} itens. "
                        "Consulte a aba Produtos para revisar o restante."
                    )
            st.caption("Esta lista é informativa; os estados só mudam quando você os edita na aba Produtos.")

    with performance_col:
        with st.container(border=True):
            st.subheader("Produtos com atividade")
            top_products = build_top_products(df, limit=5)
            if top_products.empty:
                st.info("Ainda não há cliques, pedidos ou comissões registrados para comparar produtos.")
            else:
                st.dataframe(top_products, width="stretch", hide_index=True)
                st.caption("A pontuação usa o mesmo cálculo do publicador para manter a prioridade consistente.")

            st.markdown("**Desempenho por categoria**")
            category_metrics = build_category_performance(df)
            if not category_metrics.empty and int(category_metrics[["Cliques", "Pedidos"]].to_numpy().sum()) > 0:
                st.bar_chart(
                    category_metrics.head(8).set_index("Categoria")[["Cliques", "Pedidos"]],
                    horizontal=True,
                    height=260,
                    width="stretch",
                )
            else:
                st.info("O gráfico aparecerá quando houver cliques ou pedidos reais registrados.")

    st.divider()
    st.subheader("Fila manual estimada")
    st.caption(
        "Prévia somente leitura dos produtos elegíveis para o Pinterest. Os textos de WhatsApp, Instagram "
        "e TikTok são preparados manualmente na aba Anúncios e não entram nesta fila."
    )
    manual_channels = enabled_channels({
        "PINTEREST_PUBLISH_ENABLED": parse_bool(
            secret("pinterest_publish_enabled", False), default=False
        ),
    })
    manual_credentials_ready = bool(secret("github_token")) and bool(manual_channels) and all(
        secret("pinterest_access_token") and secret("pinterest_board_id")
        for channel in manual_channels
    )
    if not manual_channels:
        st.info("Habilite o opt-in manual do Pinterest na aba Canais para visualizar a fila de Pins.")
    elif not manual_credentials_ready:
        st.warning("A fila ficará disponível quando o acesso ao GitHub e os Secrets do Pinterest estiverem configurados.")
    else:
        queue_now = datetime.now(timezone.utc)
        due_items = rank_candidates(df, queue_now, manual_channels)
        cooldown_until = publication_cooldown_until(df, hours=4)
        if cooldown_until is not None and queue_now < cooldown_until:
            st.info(
                "Intervalo global ativo; a fila não poderá publicar antes de "
                f"{cooldown_until.isoformat()}."
            )
        if due_items:
            queue_rows = []
            for position, (_, row) in enumerate(due_items, start=1):
                queue_rows.append({
                    "Ordem": position,
                    "ID": int(row["id"]),
                    "Produto": row["nome"],
                    "Preço": row["preco"],
                    "Pinterest": row["pinterest_status"],
                    "Score": round(score(row), 2),
                })
            st.dataframe(
                pd.DataFrame(queue_rows),
                width="stretch",
                hide_index=True,
            )
            st.caption(
                "O publicador cria no máximo um Pin por execução; o workflow agendado permanece separado e bloqueado por opt-in."
            )
        else:
            st.info("Nenhuma oferta está ativa, aprovada e elegível para o Pinterest.")

with suggestions_tab:
    st.subheader("🔎 10 oportunidades do mês")
    st.caption(
        "Compare sinais de mercado de TikTok Shop, Shopee e Amazon com seus próprios cliques, pedidos e comissões mensais."
    )
    st.info(
        "Os dados não são preenchidos por estimativa do app. Envie um arquivo de tendências obtido de uma fonte que você está autorizado a usar "
        "e, se disponível, seu relatório mensal de afiliados. A página não acessa contas privadas, não raspa marketplaces e não altera o catálogo nem publica produtos."
        " Os arquivos são processados nesta sessão e não são salvos no catálogo do GitHub."
    )
    st.markdown(
        "Para TikTok Shop, use dados que você possa exportar ou consultar legitimamente na Central do Vendedor; "
        "consulte o [guia oficial de Oportunidades de Produtos](https://seller.tiktok.com/br/blog/como-encontrar-os-produtos-mais-vendidos-no-tiktok-shop-brasil-um-guia-para-vendedores/10026318/?lang=pt-BR). "
        "Não extraia dados do SoldTrack por robôs nem em massa; confira os [termos do serviço](https://soldtrack.io/termos)."
    )

    st.markdown("### 🌐 Buscar tendências atuais na web")
    st.caption(
        "Pesquisa manual pela Tavily Search API em páginas públicas recentes. O texto da busca é enviado à Tavily; "
        "não inclua dados pessoais nem segredos. A busca não acessa contas privadas nem extrai páginas de marketplace."
    )
    tavily_key = str(secret("tavily_api_key") or "").strip()
    if not tavily_key:
        st.warning(
            "Para habilitar a busca web, configure `tavily_api_key` nos Secrets do Streamlit Cloud. "
            "A chave não deve ser colada nesta página nem no repositório."
        )
        st.markdown(
            "Crie uma chave no [painel Tavily](https://app.tavily.com/home) e consulte os "
            "[créditos e planos](https://tavily.com/pricing)."
        )

    web_platforms = st.multiselect(
        "Marketplaces para pesquisar",
        options=list(SUPPORTED_PLATFORMS),
        default=list(SUPPORTED_PLATFORMS),
        key="web_trend_platforms",
    )
    web_period_options = {
        "Últimas 24 horas": "day",
        "Última semana": "week",
        "Último mês": "month",
    }
    web_period_label = st.radio(
        "Recência das páginas",
        options=list(web_period_options),
        index=1,
        horizontal=True,
        key="web_trend_period",
    )
    web_keywords = st.text_input(
        "Categoria ou palavras para refinar (opcional)",
        max_chars=160,
        key="web_trend_keywords",
        placeholder="Ex.: organização para casa, beleza, acessórios para celular",
    )
    st.caption(
        "Cada marketplace selecionado dispara uma consulta à Tavily (até 3 por clique), sujeita aos limites do seu plano. "
        "Nenhuma consulta é feita automaticamente."
    )
    search_col, clear_col = st.columns([3, 1])
    search_clicked = search_col.button(
        "🔎 Buscar tendências atuais na web",
        type="primary",
        disabled=not tavily_key or not web_platforms,
        key="run_web_trend_search",
    )
    has_saved_search = bool(
        st.session_state.get("web_trend_search_results")
        or st.session_state.get("web_trend_search_errors")
        or st.session_state.get("web_trend_search_meta")
    )
    clear_clicked = clear_col.button(
        "Limpar busca",
        disabled=not has_saved_search,
        key="clear_web_trend_search",
        help="Remove da sessão os resultados e a consulta anterior.",
    )
    if clear_clicked:
        for state_key in (
            "web_trend_search_results",
            "web_trend_search_errors",
            "web_trend_search_meta",
        ):
            st.session_state.pop(state_key, None)
        st.rerun()

    if search_clicked:
        found_results = []
        search_errors = []
        with st.spinner("Pesquisando páginas recentes e reunindo as fontes…"):
            for platform in web_platforms:
                try:
                    found_results.extend(search_current_trends(
                        tavily_key,
                        [platform],
                        time_range=web_period_options[web_period_label],
                        keywords=web_keywords,
                    ))
                except WebTrendSearchError as exc:
                    search_errors.append(str(exc))
        st.session_state["web_trend_search_results"] = found_results
        st.session_state["web_trend_search_errors"] = search_errors
        st.session_state["web_trend_search_meta"] = {
            "platforms": list(web_platforms),
            "period": web_period_label,
            "keywords": " ".join(str(web_keywords or "").split()),
            "searched_at": datetime.now(timezone.utc).isoformat(),
        }

    for search_error in st.session_state.get("web_trend_search_errors", []):
        st.warning(search_error)

    st.caption(
        "A busca retorna páginas e resumos com fonte, não dados de vendas confirmados nem uma classificação oficial de produtos. "
        "Confira a data e abra as fontes antes de usar uma tendência. Os resultados ficam nesta sessão e não são adicionados "
        "à lista comparativa ou ao catálogo."
    )
    web_results = st.session_state.get("web_trend_search_results", [])
    web_meta = st.session_state.get("web_trend_search_meta")
    if web_meta:
        searched_at = datetime.fromisoformat(web_meta["searched_at"]).astimezone(timezone.utc)
        source_count = sum(len(item.get("sources", [])) for item in web_results)
        st.caption(
            f"Última busca: {searched_at.strftime('%d/%m/%Y %H:%M UTC')} · "
            f"{', '.join(web_meta['platforms'])} · {web_meta['period']} · {source_count} fonte(s)"
            + (f" · Filtro: {web_meta['keywords']}" if web_meta["keywords"] else "")
        )
        summary_a, summary_b = st.columns(2)
        summary_a.metric("Marketplaces consultados", len(web_meta["platforms"]))
        summary_b.metric("Fontes públicas encontradas", source_count)

    for web_result in web_results:
        with st.expander(f"{web_result['platform']} — {len(web_result['sources'])} fonte(s)", expanded=True):
            st.caption(f"Consulta enviada: {web_result['query']}")
            if web_result["answer"]:
                st.markdown("**Resumo gerado pela busca (confira nas fontes):**")
                st.text(web_result["answer"])
            if web_result["sources"]:
                for source in web_result["sources"]:
                    with st.container(border=True):
                        source_col, link_col = st.columns([5, 1])
                        source_col.text(source["title"])
                        source_col.caption(
                            "Publicação/atualização estimada: "
                            + (source["published_date"] or "data não identificada")
                        )
                        source_col.text(source["snippet"])
                        link_col.link_button("Abrir fonte", source["url"])
            else:
                st.info("A pesquisa não retornou páginas públicas utilizáveis para este marketplace.")

    template_col_a, template_col_b = st.columns(2)
    template_col_a.download_button(
        "Baixar modelo de tendências CSV",
        data=template_csv(TREND_TEMPLATE_COLUMNS),
        file_name="modelo_tendencias_produtos.csv",
        mime="text/csv",
        key="download_trend_template",
    )
    template_col_b.download_button(
        "Baixar modelo de desempenho CSV",
        data=template_csv(PERFORMANCE_TEMPLATE_COLUMNS),
        file_name="modelo_desempenho_afiliados.csv",
        mime="text/csv",
        key="download_affiliate_template",
    )
    with st.expander("Como preparar os arquivos", expanded=False):
        st.markdown(
            "**Tendências:** preencha `mes` no formato `AAAA-MM`, `plataforma` (TikTok Shop, Shopee ou Amazon), "
            "`produto` e `vendas_30d`. Categoria, preço, crescimento, número de ofertas concorrentes, fonte e URL da fonte são opcionais. "
            "Use uma linha por produto/plataforma/mês."
        )
        st.markdown(
            "**Seus resultados:** use `mes`, `plataforma`, `produto`, `cliques`, `pedidos` e `comissao_brl`. "
            "O cruzamento usa plataforma, mês e nome do produto normalizado (sem diferença de maiúsculas ou acentos); nomes distintos não serão aproximados. "
            "Envie apenas um relatório acumulado por produto e mês para evitar somar o mesmo período duas vezes."
        )
        st.markdown(
            "**Índice:** dentro de cada plataforma, tendência considera vendas (60%), crescimento (25%) e menor concorrência (15%), "
            "renormalizando pesos quando algum sinal opcional falta. O índice dos seus dados considera conversão (70%) e comissão por clique (30%)."
        )
        st.markdown(
            "**Filtros e prioridade:** escolha o marketplace, busque parte do nome do produto ou da categoria e ordene o top 10 "
            "pela oportunidade combinada, pela tendência ou pelos seus resultados (opção disponível quando há correspondências com 10+ cliques)."
        )

    upload_trend_col, upload_performance_col = st.columns(2)
    trend_upload = upload_trend_col.file_uploader(
        "Arquivo de tendências de mercado",
        type=["csv", "xlsx"],
        key="suggestion_trend_upload",
        help="Use o modelo baixado acima. A planilha deve ter somente dados que você pode usar.",
    )
    performance_upload = upload_performance_col.file_uploader(
        "Relatório mensal dos seus afiliados (opcional)",
        type=["csv", "xlsx"],
        key="suggestion_performance_upload",
        help="O relatório melhora a classificação quando o produto e o mês correspondem exatamente.",
    )

    trend_table = None
    affiliate_table = None
    if trend_upload is not None:
        try:
            trend_raw = read_uploaded_report(trend_upload.getvalue(), trend_upload.name)
            trend_table, trend_warnings = normalize_trend_report(trend_raw)
            for warning in trend_warnings:
                st.warning(warning)
        except SuggestionDataError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"Erro ao validar o arquivo de tendências: {exc}")

    if performance_upload is not None:
        try:
            performance_raw = read_uploaded_report(performance_upload.getvalue(), performance_upload.name)
            affiliate_table, performance_warnings = normalize_performance_report(performance_raw)
            for warning in performance_warnings:
                st.warning(warning)
        except SuggestionDataError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"Erro ao validar o relatório de afiliados: {exc}")

    if trend_table is None:
        st.info(
            "Envie um arquivo de tendências para montar a lista. O arquivo de modelo contém apenas cabeçalhos, sem produtos ou números fictícios."
        )
    else:
        available_months = sorted(trend_table["mes"].dropna().unique(), reverse=True)
        selected_suggestion_month = st.selectbox(
            "Mês de referência",
            available_months,
            key="suggestion_month_filter",
        )
        month_trends = trend_table.loc[
            trend_table["mes"].eq(selected_suggestion_month)
        ].copy()
        available_platforms = sorted(month_trends["plataforma"].dropna().unique())
        platform_options = [
            "Todas",
            *available_platforms,
        ]
        filter_col, search_filter_col = st.columns(2)
        platform_filter = filter_col.selectbox(
            "Marketplace",
            platform_options,
            key="suggestion_platform_filter",
        )
        product_filter = search_filter_col.text_input(
            "Filtrar produto ou categoria",
            key="suggestion_product_filter",
            placeholder="Ex.: organizador, beleza",
            max_chars=100,
        ).strip().casefold()
        filtered_trends = month_trends.copy()
        if platform_filter != "Todas":
            filtered_trends = filtered_trends.loc[
                filtered_trends["plataforma"].eq(platform_filter)
            ].copy()
        if product_filter:
            product_match = filtered_trends["produto"].astype(str).str.casefold().str.contains(
                product_filter, regex=False, na=False
            )
            category_match = filtered_trends["categoria"].astype(str).str.casefold().str.contains(
                product_filter, regex=False, na=False
            )
            filtered_trends = filtered_trends.loc[product_match | category_match].copy()

        if filtered_trends.empty:
            st.info("Nenhum produto corresponde aos filtros deste mês. Ajuste o marketplace ou o texto de busca.")
        else:
            all_opportunities = rank_opportunities(
                filtered_trends,
                performance=affiliate_table,
                month=selected_suggestion_month,
                limit=len(filtered_trends),
            )
            sort_options = {
                "Melhor oportunidade combinada": "indice_oportunidade",
                "Maior sinal de tendência": "indice_tendencia",
            }
            if all_opportunities["indice_afiliado"].notna().any():
                sort_options["Melhores resultados próprios (10+ cliques)"] = "indice_afiliado"
            sort_modes = {
                "indice_oportunidade": "combined",
                "indice_tendencia": "trend",
                "indice_afiliado": "affiliate",
            }
            sort_label = st.selectbox(
                "Priorizar no top 10",
                list(sort_options),
                key="suggestion_sort_mode",
                help="Os índices são relativos dentro de cada marketplace e não preveem vendas futuras.",
            )
            ranked_opportunities = sort_ranked_opportunities(
                all_opportunities,
                mode=sort_modes[sort_options[sort_label]],
                limit=10,
            )
            shown_opportunities = ranked_opportunities
            matched_count = int(all_opportunities["dados_afiliado_mes"].sum())
            reliable_count = int(all_opportunities["cliques"].ge(10).sum())
            metric_a, metric_b, metric_c = st.columns(3)
            metric_a.metric("Exibidos (máx. 10)", len(ranked_opportunities))
            metric_b.metric("Com relatório próprio", matched_count)
            metric_c.metric("Com 10+ cliques", reliable_count)
            st.caption(
                f"{len(all_opportunities)} produto(s) após os filtros. Os indicadores de cobertura consideram todos os candidatos filtrados."
            )

            if affiliate_table is None:
                st.warning(
                    "Sem relatório mensal de afiliados: o ranking usa somente os sinais de tendência, sem presumir conversão própria."
                )
            elif not all_opportunities["dados_afiliado_mes"].any():
                st.warning(
                    "Nenhum produto filtrado encontrou correspondência exata no relatório para plataforma, mês e nome normalizado."
                )
            elif not all_opportunities["indice_afiliado"].notna().any():
                st.info(
                    "Há correspondências no relatório, mas nenhuma tem 10 cliques no mês; a tendência continua definindo a ordem."
                )

            display_names = {
                "plataforma": "Plataforma",
                "produto": "Produto",
                "categoria": "Categoria",
                "preco_brl": "Preço (R$)",
                "vendas_30d": "Vendas sinalizadas (30d)",
                "crescimento_pct": "Crescimento (%)",
                "ofertas_concorrentes": "Ofertas concorrentes",
                "cliques": "Cliques do mês",
                "pedidos": "Pedidos do mês",
                "conversao_pct": "Conversão (%)",
                "comissao_brl": "Comissão (R$)",
                "comissao_por_clique": "Comissão/clique (R$)",
                "indice_tendencia": "Índice de tendência",
                "indice_afiliado": "Índice dos seus dados",
                "indice_oportunidade": "Índice comparativo",
                "dados_afiliado_mes": "Relatório correspondente",
                "confianca": "Cobertura dos dados",
                "fonte": "Fonte",
                "url_fonte": "Link da fonte",
            }
            show_columns = [
                "plataforma", "produto", "categoria", "preco_brl", "vendas_30d",
                "crescimento_pct", "ofertas_concorrentes", "cliques", "pedidos",
                "conversao_pct", "comissao_brl", "comissao_por_clique",
                "indice_tendencia", "indice_afiliado", "indice_oportunidade",
                "dados_afiliado_mes", "confianca", "fonte", "url_fonte",
            ]
            st.dataframe(
                shown_opportunities[show_columns].rename(columns=display_names),
                width="stretch",
                hide_index=True,
                column_config={
                    "Link da fonte": st.column_config.LinkColumn("Link da fonte"),
                    "Conversão (%)": st.column_config.NumberColumn(format="%.2f"),
                    "Comissão (R$)": st.column_config.NumberColumn(format="R$ %.2f"),
                    "Comissão/clique (R$)": st.column_config.NumberColumn(format="R$ %.2f"),
                    "Índice de tendência": st.column_config.NumberColumn(format="%.1f / 100"),
                    "Índice dos seus dados": st.column_config.NumberColumn(format="%.1f / 100"),
                    "Índice comparativo": st.column_config.NumberColumn(format="%.1f / 100"),
                },
            )
            st.caption(
                "O ranking combina percentis de vendas, crescimento e concorrência com seus dados próprios quando há ao menos 10 cliques. "
                "Os valores brutos de marketplaces diferentes não são comparados diretamente; índices não são previsões de vendas. "
                "O cruzamento exige produto, plataforma e mês correspondentes."
            )
            if platform_filter == "Todas" and all_opportunities["plataforma"].nunique() > 1:
                comparison = (
                    all_opportunities.groupby("plataforma", as_index=False)["indice_oportunidade"]
                    .mean()
                    .sort_values("indice_oportunidade", ascending=False)
                    .set_index("plataforma")
                )
                st.markdown("**Comparação dos índices médios por marketplace (após filtros)**")
                st.bar_chart(comparison, horizontal=True, height=220, width="stretch")

with maintenance_tab:
    st.subheader("🛠️ Agente interno de manutenção")
    st.caption(
        "As verificações são executadas automaticamente durante a renderização do app. "
        "As correções conhecidas atuam somente na cópia de trabalho desta sessão; salvar no GitHub continua manual."
    )
    st.info(
        "O agente não altera código em produção, não expõe nem registra valores de Secrets, não troca links, "
        "não ativa/aprova produtos e nunca publica ofertas. Defeitos não reconhecidos são sinalizados para revisão."
    )
    repairs = st.session_state.get("maintenance_auto_repairs", [])
    if repairs:
        st.success("Autocorreção segura aplicada nesta sessão:")
        for repair in repairs:
            st.write(f"- {repair}")
    else:
        st.success("Nenhuma inconsistência corrigível foi encontrada na cópia de trabalho.")

    health_checks = diagnose_catalog(
        st.session_state["products_working_df"],
        github_token_present=bool(secret("github_token")),
        github_load_error=st.session_state.get("maintenance_load_error", ""),
    )
    st.markdown("**Verificações automáticas**")
    for check in health_checks:
        message = f"**{check['name']}** — {check['detail']}"
        if check["status"] == "error":
            st.error(message)
        elif check["status"] == "warning":
            st.warning(message)
        else:
            st.success(message)
    st.caption(
        "A autocorreção cobre apenas colunas essenciais ausentes, IDs inválidos/duplicados e estados de publicação "
        "sem recibo (marcados para revisão). Nomes ou links vazios exigem correção manual. "
        "Não é possível garantir reparo automático de qualquer defeito ou alteração feita fora do app."
    )

with products:
    st.subheader("📋 Planilha de produtos")
    st.caption(
        "Escolha um programa para visualizar, editar, importar e exportar somente os produtos daquela plataforma. "
        "Há uma única aprovação — Aprovado para publicação — e ela vale após a revisão dos dados e requisitos aplicáveis."
    )
    st.info(
        "Importações novas entram inativas e sem aprovação. Confirme manualmente país e link curto; preencha país, idioma e imagem. "
        "Use apenas imagens que você tenha direito de publicar. A única aprovação é a de publicação; para eBay, aprove somente após obter as autorizações EPN aplicáveis. Máximo de "
        f"{MAX_LINKS_PER_BATCH} links por lote."
    )

    selected_program_label = st.selectbox(
        "Programa afiliado / planilha",
        list(PROGRAM_OPTIONS),
        key="product_program_filter",
        help="A tabela e todos os downloads abaixo mostram somente o programa escolhido. Salvar ainda atualiza o catálogo mestre sem remover outras plataformas.",
    )
    selected_program = PROGRAM_OPTIONS[selected_program_label]

    st.markdown("**Visões rápidas do catálogo**")
    working_catalog = clean(st.session_state["products_working_df"])
    if selected_program:
        platform_mask = working_catalog["link"].map(affiliate_program).eq(selected_program)
        platform_catalog = working_catalog.loc[platform_mask].copy()
    else:
        platform_catalog = working_catalog.copy()
    categories = sorted(
        {
            value
            for value in platform_catalog["categoria"].fillna("").astype(str).str.strip()
            if value
        },
        key=str.casefold,
    )
    view_col, category_col = st.columns([1, 1])
    selected_segment = view_col.selectbox(
        "Segmento",
        CATALOG_SEGMENTS,
        key="catalog_segment_filter",
    )
    selected_category = category_col.selectbox(
        "Categoria",
        ["Todas", *categories],
        key="catalog_category_filter",
    )
    catalog_view = filter_product_catalog(
        platform_catalog,
        segment=selected_segment,
        category=None if selected_category == "Todas" else selected_category,
    )
    st.caption(
        f"{len(catalog_view)} de {len(platform_catalog)} produtos de {selected_program_label}. "
        "Esta visão é somente para consulta; não altera aprovação, estados nem a fila do publicador. "
        "A edição e os downloads abaixo seguem o mesmo filtro."
    )
    preview_columns = [
        "id", "programa", "market_country", "ad_language",
        "nome", "categoria", "preco", "link", "ativo", "aprovado_publicacao",
        "status_publicacao", "telegram_status", "pinterest_status", "cliques", "pedidos",
    ]
    st.dataframe(
        catalog_view[preview_columns],
        width="stretch",
        hide_index=True,
        column_config={
            "programa": st.column_config.TextColumn("Programa afiliado"),
            "link": st.column_config.LinkColumn("Link afiliado"),
            "ativo": st.column_config.CheckboxColumn("Ativo"),
            "aprovado_publicacao": st.column_config.CheckboxColumn("Aprovado"),
        },
    )

    st.info("Amazon/eBay exigem seus parâmetros reconhecidos. Shopee/Mercado Livre aceitam URLs HTTPS dos domínios permitidos, mas a atribuição deve ser confirmada no portal afiliado. Links curtos não revelam o país: confirme o destino antes da única aprovação de publicação.")

    editor_key = (
        f"products_editor_{st.session_state['products_editor_version']}_"
        f"{selected_program or 'todos'}"
    )
    working_df = clean(st.session_state["products_working_df"])
    if selected_program:
        visible_mask = working_df["link"].map(affiliate_program).eq(selected_program)
    else:
        visible_mask = pd.Series(True, index=working_df.index)
    previous_visible_df = working_df.loc[visible_mask].copy()
    visible_ids = set(previous_visible_df["id"].astype(int).tolist())
    edited_visible = st.data_editor(
        previous_visible_df,
        num_rows="dynamic",
        width="stretch",
        hide_index=True,
        key=editor_key,
        column_config={
            "programa": st.column_config.TextColumn("Programa afiliado"),
            "market_country": st.column_config.SelectboxColumn(
                "País de destino",
                options=["", *MARKETS.keys()],
                help="O país do destino é separado do idioma. Domínio direto de outro país bloqueia o Pin.",
            ),
            "ad_language": st.column_config.SelectboxColumn(
                "Idioma do anúncio",
                options=["", *LANGUAGES.keys()],
                help="Idioma independente do país de destino. O nome do produto é mantido como preenchido.",
            ),
            "preco": st.column_config.TextColumn(
                "Preço de referência",
                help="Não é inserido nas cópias Amazon; use somente dados permitidos pelo programa de afiliados.",
            ),
            "link": st.column_config.LinkColumn("Link afiliado original"),
            "imagem_url": st.column_config.LinkColumn("Link da foto"),
            "chamada": st.column_config.TextColumn(
                "Chamada personalizada",
                max_chars=MAX_CALLOUT_CHARS,
                help="Opcional: frase curta e verificável. Para Amazon, não inclua preço fixo. O sistema mantém o link e inclui o aviso do programa.",
            ),
            "ativo": st.column_config.CheckboxColumn("Ativo"),
            "aprovado_publicacao": st.column_config.CheckboxColumn(
                "Aprovado para publicação",
                help="Única aprovação do produto. Confirme os dados, o mercado e o link afiliado; para Pinterest, o direito de uso da imagem; para eBay, as autorizações EPN por escrito aplicáveis ao conteúdo e canal.",
            ),
            "status_publicacao": st.column_config.SelectboxColumn(
                "Estado da publicação", options=["pronto", "enviando", "enviado", "revisar"]
            ),
            "pinterest_status": st.column_config.SelectboxColumn(
                "Status Pinterest", options=["pendente", "enviado", "revisar"]
            ),
            "telegram_status": st.column_config.SelectboxColumn(
                "Status Telegram", options=["pendente", "enviado", "revisar"]
            ),
            "frequencia_dias": st.column_config.NumberColumn("Dias", min_value=1, max_value=30),
            "comissao_estimada": st.column_config.NumberColumn("Comissão", format="R$ %.2f"),
        },
        disabled=["id", "programa", "ultima_publicacao", "proxima_publicacao", "ultima_tentativa", "telegram_message_id", "pinterest_pin_id"],
    )
    edited_visible = clean(edited_visible)
    previous_by_id = {
        int(row["id"]): row
        for _, row in previous_visible_df.iterrows()
        if int(row["id"]) > 0
    }
    approval_reset = False
    for index, row in edited_visible.iterrows():
        old = previous_by_id.get(int(row["id"]))
        if parse_bool(row["aprovado_publicacao"], default=False) and (
            old is None or publication_content_changed(old, row)
        ):
            edited_visible.at[index, "aprovado_publicacao"] = False
            approval_reset = True
    if approval_reset:
        st.warning(
            "Dados do anúncio alterados. A aprovação foi removida; salve as mudanças e aprove novamente após revisar o conteúdo."
        )
    st.caption(
        "Após uma falha ambígua, confira manualmente cada destino antes de mudar seu status para pendente; "
        "isso evita republicações duplicadas."
    )
    preserved_rows = working_df.loc[~working_df["id"].isin(visible_ids)]
    edited = clean(pd.concat([preserved_rows, edited_visible], ignore_index=True))
    edited = edited.sort_values("id", kind="stable").reset_index(drop=True)
    st.session_state["products_working_df"] = edited

    with st.form("bulk_import_form", clear_on_submit=True):
        pasted_links = st.text_area(
            f"Links afiliados de {selected_program_label} (um por linha ou separados por espaço/vírgula)",
            height=150,
            placeholder=(
                "https://s.shopee.com.br/seu-link-gerado-no-portal"
                if selected_program == "shopee"
                else "https://meli.la/seu-link-gerado-no-portal"
                if selected_program == "mercadolivre"
                else "https://www.amazon.com.br/dp/ASIN?tag=SEU-ID\nhttps://www.ebay.com/itm/ITEM?campid=1234567890"
            ),
        )
        import_submitted = st.form_submit_button("➕ Adicionar links à tabela para revisão manual")

    if import_submitted:
        result = import_product_links(
            pasted_links,
            existing_links=edited["link"].tolist(),
            program_filter=selected_program or None,
        )
        if result["products"]:
            additions = pd.DataFrame(result["products"])
            combined = pd.concat([edited, additions], ignore_index=True)
            st.session_state["products_working_df"] = clean(combined)
            st.session_state["products_editor_version"] += 1
            st.session_state["bulk_import_report"] = {
                "added": len(result["products"]),
                "duplicates": result["duplicates"],
                "invalid": result["invalid"],
                "incompatible": result["incompatible"],
                "incomplete": result["incomplete"],
                "diagnostics": result["diagnostics"],
                "limit_reached": result["limit_reached"],
            }
            st.rerun()
        else:
            if not pasted_links.strip():
                st.warning("Cole pelo menos um link para importar.")
            elif result["duplicates"] or result["invalid"]:
                st.warning(
                    f"Nenhum produto novo adicionado. Duplicados: {len(result['duplicates'])}; "
                    f"links inválidos/sem rastreamento: {len(result['invalid'])}; "
                    f"links de outra plataforma: {len(result['incompatible'])}."
                )
            else:
                st.warning("Nenhum link novo compatível com o programa escolhido foi encontrado no lote.")
            if result["invalid"]:
                st.caption("Links ignorados por domínio/formato:")
                st.code("\n".join(result["invalid"][:10]))
            if result["incompatible"]:
                st.caption(f"Links ignorados porque não pertencem a {selected_program_label}:")
                st.code("\n".join(result["incompatible"][:10]))

    report = st.session_state.pop("bulk_import_report", None)
    if report:
        st.success(
            f"{report['added']} produto(s) adicionado(s) à tabela como inativos e não aprovados. "
            "Revise os dados e clique em Salvar produtos quando estiver pronto."
        )
        if report["incomplete"]:
            st.warning(
                f"{len(report['incomplete'])} link(s) aguardam preenchimento manual de nome e imagem. "
                "Preços não são extraídos nem confiados automaticamente."
            )
        if report.get("diagnostics"):
            with st.expander("🔎 Revisão manual dos links importados", expanded=True):
                for item in report["diagnostics"]:
                    st.markdown(f"**{item['programa']}** — {item['link']}")
                    st.caption(item["nota"])
                    st.warning("Faltando: " + ", ".join(item["faltando"]))
                st.info("A importação não acessa páginas de produto nem altera parâmetros de atribuição.")
        if report["duplicates"]:
            st.info(f"{len(report['duplicates'])} link(s) duplicado(s) foram ignorados.")
        if report["invalid"]:
            st.warning(f"{len(report['invalid'])} link(s) inválidos, sem tag/campid exigidos ou fora dos domínios aceitos foram ignorados.")
            st.code("\n".join(report["invalid"][:10]))
        if report.get("incompatible"):
            st.warning(f"{len(report['incompatible'])} link(s) de outro programa foram ignorados; a planilha atual é {selected_program_label}.")
            st.code("\n".join(report["incompatible"][:10]))
        if report["limit_reached"]:
            st.info(f"O lote foi limitado a {MAX_LINKS_PER_BATCH} links. Envie o restante em outro lote.")

    if st.button("💾 Salvar produtos", type="primary"):
        ok, message = save(edited, sha)
        (st.success if ok else st.error)(message)
        if ok:
            st.rerun()

    st.caption(f"Baixe somente os produtos de {selected_program_label} nos formatos CSV, Excel, TSV ou JSON.")
    export_source = clean(edited)
    if selected_program:
        export_source = export_source.loc[
            export_source["link"].map(affiliate_program).eq(selected_program)
        ].copy()
    exports = build_exports(
        export_source,
        filename_prefix=f"axadinhos_vippe_{selected_program or 'todos'}",
    )
    download_columns = st.columns(len(exports))
    for column, (format_name, export) in zip(download_columns, exports.items()):
        column.download_button(
            f"⬇️ {format_name}",
            data=export["data"],
            file_name=export["file_name"],
            mime=export["mime"],
            key=f"download_products_{format_name.casefold()}",
            width="stretch",
        )

with markets_tab:
    st.subheader("🌍 Anúncios por mercado")
    st.caption(
        "Escolha país e produto para gerar rascunhos. País de destino, idioma do anúncio e link afiliado são campos separados; "
        "esta aba não cria Pins nem envia mensagens."
    )
    st.info(
        "Alemanha é o primeiro mercado preparado. Também estão configurados Brasil, Estados Unidos, Reino Unido, França, Itália e Espanha. "
        "O sistema preserva o título cadastrado, sem tradução automática do nome do produto."
    )
    country_code = st.selectbox(
        "País de destino",
        list(MARKETS),
        index=0,
        format_func=lambda code: f"{MARKETS[code]['name']} ({code})",
        key="market_destination_select",
    )
    current_products = clean(st.session_state["products_working_df"])
    country_products = current_products[
        current_products["market_country"].astype(str).str.upper().eq(country_code)
    ]
    if country_products.empty:
        st.warning(
            "Nenhum produto está associado a este mercado. Importe um link do domínio local ou escolha país/idioma na tabela, "
            "revise o link e salve."
        )
    else:
        product_labels = {
            f"{int(row['id'])} — {row['nome'] or '(sem nome)'} — {row['programa']} — {row['ad_language']}": index
            for index, row in country_products.iterrows()
        }
        selected_product_label = st.selectbox(
            "Produto do mercado",
            list(product_labels),
            key="market_product_select",
        )
        market_row = country_products.loc[product_labels[selected_product_label]]
        language = str(market_row.get("ad_language", ""))
        st.write("**Idioma do anúncio:**", LANGUAGES.get(language, {}).get("label", "Não selecionado"))
        st.write("**Programa identificado pelo link:**", market_row["programa"])
        st.write("**Link afiliado original:**")
        st.code(str(market_row["link"]), language=None)
        errors = validate_market_context(market_row)
        if errors:
            for error in errors:
                st.warning(error)
        else:
            st.success("País, idioma, programa e link são compatíveis.")
        if st.button(
            "Gerar anúncios localizados",
            type="primary",
            disabled=bool(errors),
            key="generate_market_ads",
        ):
            try:
                localized = build_localized_market_copies(market_row)
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.success(
                    f"Rascunhos preparados para {localized['country_name']} em {localized['language_name']}. "
                    "Revise os textos e as regras locais antes de compartilhar."
                )
                pinterest_market, telegram_market, whatsapp_market, instagram_market, tiktok_market = st.tabs([
                    "Pinterest", "Telegram", "WhatsApp", "Instagram", "TikTok"
                ])
                with pinterest_market:
                    st.markdown("**Título (mantido como cadastrado)**")
                    st.code(localized["pinterest_title"], language=None)
                    st.markdown("**Descrição**")
                    st.code(localized["pinterest_description"], language=None)
                    st.markdown("**Link de destino original**")
                    st.code(localized["pinterest_link"], language=None)
                with telegram_market:
                    st.caption("Rascunho localizado com aviso de afiliado e URL original; a publicação exige opt-in e aprovação.")
                    st.code(localized["telegram"], language=None)
                with whatsapp_market:
                    if localized["whatsapp"]:
                        st.code(localized["whatsapp"], language=None)
                    else:
                        st.warning(localized["whatsapp_warning"])
                with instagram_market:
                    st.code(localized["instagram"], language=None)
                    st.caption("Link para colocar manualmente na bio:")
                    st.code(localized["instagram_bio_link"], language=None)
                with tiktok_market:
                    st.code(localized["tiktok"], language=None)
                    st.caption("Link para a superfície de perfil permitida:")
                    st.code(localized["tiktok_profile_link"], language=None)

with ads:
    if len(df):
        product_labels = {
            f"{int(row['id'])} — {row['nome']}": index
            for index, row in df.iterrows()
        }
        selected_label = st.selectbox(
            "Produto para preparar",
            list(product_labels),
            key="manual_copy_product_select",
        )
        selected_row = df.loc[product_labels[selected_label]]
        whatsapp_webhook_enabled = parse_bool(
            secret("whatsapp_draft_webhook_enabled", False), default=False
        )
        whatsapp_webhook_url = secret("whatsapp_draft_webhook_url")
        whatsapp_webhook_secret = secret("whatsapp_draft_webhook_secret")
        whatsapp_webhook_admin_pin = secret("whatsapp_draft_webhook_admin_pin")
        selected_product_approved = (
            parse_bool(selected_row.get("ativo", False), default=False)
            and parse_bool(selected_row.get("aprovado_publicacao", False), default=False)
        )
        st.caption(
            "Escolha um formato e copie a composição. A prévia Pinterest coincide com o título e a descrição do Pin; "
            "se habilitado, o botão WhatsApp encaminha um rascunho ao seu endpoint; "
            "não envia mensagens nem publica conteúdo. "
            "O preço Amazon é omitido; os links afiliados são preservados sem alteração."
        )
        if not (
            parse_bool(selected_row.get("ativo", False), default=False)
            and parse_bool(selected_row.get("aprovado_publicacao", False), default=False)
        ):
            st.info("Este item ainda não está ativo e aprovado. O texto é apenas uma prévia; revise e aprove antes de publicar por conta própria.")
        try:
            manual_copies = build_manual_copies(selected_row)
        except SocialCopyError as exc:
            st.warning(str(exc))
        else:
            pinterest_tab, telegram_tab, whatsapp_tab, instagram_tab, tiktok_tab = st.tabs([
                "Pinterest — Pin linkado",
                "Telegram — mensagem",
                "WhatsApp — mensagem",
                "Instagram — legenda",
                "TikTok — texto manual",
            ])
            with pinterest_tab:
                st.caption(
                    "Prévia para o Pin: o título e a descrição abaixo são os mesmos que o publicador envia à API. "
                    "O link fica no campo de destino do Pin, preservando a URL afiliada original."
                )
                st.markdown("**Título do Pin**")
                st.code(manual_copies["pinterest_title"], language=None)
                st.markdown("**Descrição do Pin**")
                st.code(manual_copies["pinterest_description"], language=None)
                st.markdown("**Link de destino (URL afiliada original)**")
                st.code(manual_copies["pinterest_link"], language=None)
                st.caption(
                    "A criação pela API continua separada e exige produto ativo/aprovado, imagem pública HTTPS, "
                    "Board ID, credenciais e publicação manual habilitada. Prefira Pins originais e evite repetir "
                    "conteúdo afiliado ou publicar em grande volume."
                )
            with telegram_tab:
                st.caption(
                    "Prévia para o destino Telegram configurado. O texto preserva o link afiliado e a divulgação comercial; "
                    "o envio real só ocorre na aba Canais, após ativação explícita e revisão do produto."
                )
                st.code(manual_copies["telegram"], language=None)
            with whatsapp_tab:
                st.caption("Mensagem curta com link original. Compartilhe apenas com quem consentiu e respeite pedidos para parar.")
                if manual_copies["whatsapp"]:
                    st.code(manual_copies["whatsapp"], language=None)
                else:
                    st.warning(manual_copies["whatsapp_warning"])
                st.divider()
                st.markdown("**Webhook opcional para preparar um rascunho**")
                if not manual_copies["whatsapp"]:
                    st.info("Handoff indisponível até a única aprovação de publicação; para eBay, ela pressupõe a autorização escrita EPN específica para mensageria.")
                elif not whatsapp_webhook_enabled:
                    st.info("Desativado por padrão. O webhook só pode ser acionado manualmente após configuração nos Secrets.")
                elif (
                    not whatsapp_webhook_url
                    or not whatsapp_webhook_secret
                    or len(str(whatsapp_webhook_admin_pin)) < 16
                ):
                    st.warning("Webhook habilitado, mas faltam URL HTTPS, segredo HMAC e/ou PIN administrativo forte nos Secrets.")
                elif not selected_product_approved:
                    st.warning("O handoff exige produto ativo e aprovado manualmente.")
                else:
                    st.caption(
                        "O app encaminha apenas um rascunho para seu endpoint. O payload não inclui destinatários, "
                        "define send=false e não chama a API do WhatsApp."
                    )
                    product_key = str(selected_row.get("id", ""))
                    draft_hash = hashlib.sha256(manual_copies["whatsapp"].encode("utf-8")).hexdigest()[:16]
                    confirmation_key = f"whatsapp_draft_confirm_{product_key}_{draft_hash}"
                    accepted_key = f"whatsapp_draft_accepted_{product_key}_{draft_hash}"
                    if st.session_state.get(accepted_key):
                        st.success("Este rascunho já foi aceito pelo endpoint nesta sessão; não o reenviamos automaticamente.")
                    else:
                        entered_admin_pin = st.text_input(
                            "PIN administrativo do webhook",
                            type="password",
                            key=f"whatsapp_draft_admin_pin_{product_key}_{draft_hash}",
                        )
                        if not verify_whatsapp_webhook_admin_pin(
                            entered_admin_pin,
                            str(whatsapp_webhook_admin_pin),
                        ):
                            st.info("Informe o PIN administrativo configurado nos Secrets para desbloquear o handoff.")
                        else:
                            confirmed_handoff = st.checkbox(
                                "Confirmo que controlo este endpoint HTTPS e que ele criará somente um rascunho, sem enviar mensagens.",
                                key=confirmation_key,
                            )
                            if st.button(
                                "Encaminhar rascunho ao webhook WhatsApp",
                                disabled=not confirmed_handoff,
                                key=f"whatsapp_draft_send_{product_key}_{draft_hash}",
                            ):
                                try:
                                    send_whatsapp_draft_webhook(
                                        selected_row,
                                        enabled=whatsapp_webhook_enabled,
                                        webhook_url=str(whatsapp_webhook_url),
                                        signing_secret=str(whatsapp_webhook_secret),
                                        session=requests,
                                    )
                                    st.session_state[accepted_key] = True
                                    st.success(
                                        "Endpoint aceitou o rascunho. Isso confirma somente o handoff HTTP; "
                                        "não confirma envio nem entrega no WhatsApp."
                                    )
                                except WhatsAppDraftWebhookError as exc:
                                    st.error(str(exc))
            with instagram_tab:
                st.caption("Legenda enxuta com chamada para a bio; a URL afiliada fica separada para você colocar no perfil.")
                st.code(manual_copies["instagram"], language=None)
                st.markdown("**URL afiliada original — para o link da bio:**")
                st.code(manual_copies["instagram_bio_link"], language=None)
            with tiktok_tab:
                st.caption("Texto curto com CTA para o perfil. Use a URL somente em uma superfície permitida e ative a divulgação comercial nativa do TikTok.")
                st.code(manual_copies["tiktok"], language=None)
                st.markdown("**URL afiliada original — separada da legenda:**")
                st.code(manual_copies["tiktok_profile_link"], language=None)
                st.caption(manual_copies["tiktok_disclosure_reminder"])
    else:
        st.info("Cadastre produtos primeiro.")


with channels_tab:
    st.subheader("📣 Canais")
    st.write(
        "Telegram e Pinterest podem publicar somente em destinos configurados e habilitados explicitamente. "
        "WhatsApp, Instagram e TikTok continuam com preparação manual; o webhook opcional do WhatsApp apenas encaminha rascunhos."
    )
    st.info(
        "Telegram publica no único canal/grupo configurado, não envia mensagens diretas em massa. "
        "Use apenas um destino que você administra ou tem autorização para publicar, e respeite consentimento e regras da plataforma."
    )

    whatsapp_hook_enabled = parse_bool(secret("whatsapp_draft_webhook_enabled", False), default=False)
    whatsapp_hook_url = secret("whatsapp_draft_webhook_url")
    whatsapp_hook_secret = secret("whatsapp_draft_webhook_secret")
    whatsapp_hook_admin_pin = secret("whatsapp_draft_webhook_admin_pin")
    hook_ready = bool(
        whatsapp_hook_url
        and len(str(whatsapp_hook_secret)) >= 32
        and len(str(whatsapp_hook_admin_pin)) >= 16
    )
    with st.expander("Webhook opcional de rascunho WhatsApp"):
        st.caption(
            "É um handoff manual de rascunho, não o webhook oficial da Meta e não envia mensagens. "
            "O endpoint deve verificar HMAC/Idempotency-Key e respeitar send=false. Não será executado pelo cron."
        )
        st.code(
            'whatsapp_draft_webhook_enabled = false\n'
            'whatsapp_draft_webhook_url = "https://SEU-ENDPOINT-HTTPS/webhook/SEU-ID"\n'
            'whatsapp_draft_webhook_secret = "CHAVE_ALEATORIA_DE_PELO_MENOS_32_CARACTERES"\n'
            'whatsapp_draft_webhook_admin_pin = "PIN_ALEATORIO_PRIVADO_DE_PELO_MENOS_16_CARACTERES"',
            language="toml",
        )
        st.write(
            "Estado do webhook:",
            "Ativo; campos mínimos presentes, URL validada no clique" if whatsapp_hook_enabled and hook_ready
            else "Desativado ou incompleto",
        )
        st.info(
            "URL, chave HMAC e PIN são lidos somente dos Secrets e nunca exibidos. Configure apenas um endpoint que você controla; "
            "nenhum telefone ou lista de contatos é enviado."
        )

    github_token = secret("github_token")
    telegram_token = secret("telegram_publisher_bot_token")
    telegram_chat_id = secret("telegram_publisher_chat_id")
    telegram_enabled = parse_bool(secret("telegram_publish_enabled", False), default=False)
    pinterest_token = secret("pinterest_access_token")
    pinterest_board_id = secret("pinterest_board_id")
    pinterest_enabled = parse_bool(secret("pinterest_publish_enabled", False), default=False)

    with st.expander("Configurar Telegram nos Streamlit Secrets"):
        st.caption(
            "Crie/seleciona o bot pelo @BotFather, mantenha o token privado e adicione o bot ao canal/grupo autorizado com permissão para publicar. "
            "Não use tokens antigos se estiver criando um bot novo."
        )
        st.code(
            'telegram_publisher_bot_token = "TOKEN_DO_BOT_TELEGRAM"\n'
            'telegram_publisher_chat_id = "@SEU_CANAL_OU_ID_NUMERICO"\n'
            'telegram_publish_enabled = false',
            language="toml",
        )
        st.write("Telegram — token presente:", "✅" if telegram_token else "❌")
        st.write("Telegram — destino presente:", "✅" if telegram_chat_id else "❌")
        st.write("Telegram — publicação manual:", "✅" if telegram_enabled else "⏸️")

    with st.expander("Configurar Pinterest nos Streamlit Secrets"):
        st.caption("Adicione as credenciais em Manage app → Settings → Secrets. Não cole tokens no chat, na planilha nem no código.")
        st.code(
            'pinterest_access_token = "TOKEN_OAUTH_DO_PINTEREST"\n'
            'pinterest_board_id = "ID_NUMERICO_DO_BOARD"\n'
            'pinterest_publish_enabled = false',
            language="toml",
        )
        st.write("Pinterest — token OAuth:", "✅" if pinterest_token else "❌")
        st.write("Pinterest — Board ID:", "✅" if pinterest_board_id else "❌")
        st.write("Pinterest — publicação manual:", "✅" if pinterest_enabled else "⏸️")

    if not github_token:
        st.warning("Publicação bloqueada: configure github_token para salvar recibos e estados no CSV do GitHub.")
    if telegram_enabled and (not telegram_token or not telegram_chat_id):
        st.warning("Telegram está habilitado, mas faltam telegram_publisher_bot_token e/ou telegram_publisher_chat_id.")
    if pinterest_enabled and (not pinterest_token or not pinterest_board_id):
        st.warning("Pinterest está habilitado, mas faltam pinterest_access_token e/ou pinterest_board_id.")

    requested_channels = enabled_channels({
        "TELEGRAM_PUBLISH_ENABLED": telegram_enabled,
        "PINTEREST_PUBLISH_ENABLED": pinterest_enabled,
    })
    if len(df):
        product_labels = {
            f"{int(row['id'])} — {row['nome']}": index
            for index, row in df.iterrows()
        }
        selected_label = st.selectbox(
            "Produto para publicação",
            list(product_labels),
            key="channel_product_select",
        )
        selected_row = df.loc[product_labels[selected_label]]
        now = datetime.now(timezone.utc)
        product_is_approved = (
            parse_bool(selected_row.get("ativo", True), default=True)
            and parse_bool(selected_row.get("aprovado_publicacao", False), default=False)
        )
        product_is_due = is_due(selected_row, now, requested_channels)
        cooldown_until = publication_cooldown_until(df, hours=4)
        cooldown_active = cooldown_until is not None and now < cooldown_until

        preflight_errors = []
        credentials_ready = bool(requested_channels)
        for channel in requested_channels:
            if channel == "telegram":
                credentials_ready = credentials_ready and bool(telegram_token and telegram_chat_id)
                if telegram_token and telegram_chat_id and product_is_approved and selected_row.get("telegram_status") == "pendente":
                    try:
                        build_telegram_payload(selected_row, str(telegram_chat_id))
                    except TelegramPublisherError as exc:
                        preflight_errors.append("Telegram: " + str(exc))
            else:
                credentials_ready = credentials_ready and bool(pinterest_token and pinterest_board_id)
                if pinterest_token and pinterest_board_id and product_is_approved and selected_row.get("pinterest_status") == "pendente":
                    try:
                        build_pin_payload(selected_row, str(pinterest_board_id))
                    except PinterestPublisherError as exc:
                        preflight_errors.append("Pinterest: " + str(exc))

        can_publish = bool(
            github_token and credentials_ready and product_is_approved and product_is_due
            and not cooldown_active and not preflight_errors
        )
        if not product_is_approved:
            st.warning("Publicação bloqueada: revise e ative o produto, depois aprove-o manualmente.")
        elif requested_channels and not product_is_due:
            st.warning("Produto ainda não elegível. Confira mercado/link, status por canal, aprovação e frequência.")
        if cooldown_active:
            st.info(f"Intervalo global mínimo de quatro horas ativo até {cooldown_until.isoformat()}.")
        for error in preflight_errors:
            st.warning("Pré-validação bloqueou a ação antes de qualquer envio. " + error)
        if not requested_channels:
            st.info("Telegram e Pinterest começam desativados. Habilite apenas o canal que deseja usar nos Streamlit Secrets.")

        if requested_channels == ["telegram"]:
            button_label = "🚀 Publicar somente no Telegram"
            destination_label = "Telegram"
        elif requested_channels == ["pinterest"]:
            button_label = "🚀 Criar Pin linkado no Pinterest"
            destination_label = "Pinterest"
        elif requested_channels:
            button_label = "🚀 Publicar no Telegram + Pinterest (sequencial)"
            destination_label = "Telegram + Pinterest, em sequência"
        else:
            button_label = "🔒 Habilite Telegram ou Pinterest"
            destination_label = "Nenhum canal habilitado"
        if requested_channels:
            st.caption(
                f"Destino: {destination_label}. Produtos precisam estar ativos/aprovados e a publicação gera conteúdo público. "
                "Cada resultado é gravado no CSV antes do próximo canal; falhas ambíguas exigem revisão manual."
            )

        if st.button(button_label, type="primary", disabled=not can_publish):
            publish_env = {
                "PUBLISH_CONFIRMED": "true",
                "GH_AUTOMATION_TOKEN": str(github_token),
                "GITHUB_TOKEN": str(github_token),
                "TELEGRAM_PUBLISH_ENABLED": str(telegram_enabled).lower(),
                "TELEGRAM_PUBLISHER_BOT_TOKEN": str(telegram_token or ""),
                "TELEGRAM_PUBLISHER_CHAT_ID": str(telegram_chat_id or ""),
                "PINTEREST_PUBLISH_ENABLED": str(pinterest_enabled).lower(),
                "PINTEREST_ACCESS_TOKEN": str(pinterest_token or ""),
                "PINTEREST_BOARD_ID": str(pinterest_board_id or ""),
            }
            try:
                publish_offer(environ=publish_env, session=requests, product_id=selected_row["id"])
                st.success(f"Publicação concluída em {destination_label}; recibo(s) salvo(s) na base do GitHub.")
                st.rerun()
            except Exception as exc:
                st.error(
                    "Publicação bloqueada ou falhou: "
                    + redact_secrets(exc, github_token, telegram_token, pinterest_token)
                )
    else:
        st.info("Cadastre produtos primeiro.")
