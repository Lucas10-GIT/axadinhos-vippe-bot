"""Import and rank authorized marketplace trend and affiliate performance reports.

The module intentionally does not scrape marketplaces or generate sample data.
"""

from __future__ import annotations

import io
import math
import re
import unicodedata
from typing import Any

import pandas as pd


PLATFORM_LABELS = {
    "tiktok": "TikTok Shop",
    "tiktok shop": "TikTok Shop",
    "tiktokshop": "TikTok Shop",
    "shopee": "Shopee",
    "amazon": "Amazon",
    "amazon associados": "Amazon",
}
PLATFORMS = ("TikTok Shop", "Shopee", "Amazon")
TREND_TEMPLATE_COLUMNS = (
    "mes",
    "plataforma",
    "produto",
    "categoria",
    "preco_brl",
    "vendas_30d",
    "crescimento_pct",
    "ofertas_concorrentes",
    "fonte",
    "url_fonte",
)
PERFORMANCE_TEMPLATE_COLUMNS = (
    "mes",
    "plataforma",
    "produto",
    "cliques",
    "pedidos",
    "comissao_brl",
)
TREND_REQUIRED_COLUMNS = ("mes", "plataforma", "produto", "vendas_30d")
PERFORMANCE_REQUIRED_COLUMNS = (
    "mes",
    "plataforma",
    "produto",
    "cliques",
    "pedidos",
    "comissao_brl",
)
MIN_CLICKS_FOR_RANKING = 10
RANK_SORT_COLUMNS = {
    "combined": "indice_oportunidade",
    "trend": "indice_tendencia",
    "affiliate": "indice_afiliado",
}


class SuggestionDataError(ValueError):
    """Raised when an uploaded report does not match the documented template."""


def sort_ranked_opportunities(
    opportunities: pd.DataFrame,
    *,
    mode: str = "combined",
    limit: int = 10,
) -> pd.DataFrame:
    """Sort scored candidates by a chosen signal, keeping stable tie-breakers."""
    if mode not in RANK_SORT_COLUMNS:
        raise SuggestionDataError("Modo de ordenação de sugestões inválido.")
    if opportunities.empty:
        return opportunities.copy().reset_index(drop=True)
    score_column = RANK_SORT_COLUMNS[mode]
    required = {score_column, "indice_tendencia", "plataforma", "produto"}
    if not required.issubset(opportunities.columns):
        raise SuggestionDataError("A tabela não contém as colunas necessárias para ordenar sugestões.")
    return (
        opportunities.sort_values(
            [score_column, "indice_tendencia", "plataforma", "produto"],
            ascending=[False, False, True, True],
            na_position="last",
            kind="stable",
        )
        .head(max(0, int(limit)))
        .reset_index(drop=True)
    )


def _plain(value: Any) -> str:
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value).strip()


def _key(value: Any) -> str:
    text = unicodedata.normalize("NFKD", _plain(value))
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = re.sub(r"[^a-zA-Z0-9]+", " ", text.casefold())
    return " ".join(text.split())


def normalize_platform(value: Any) -> str:
    return PLATFORM_LABELS.get(_key(value), "")


def _month(value: Any) -> str:
    text = _plain(value)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:\s.*)?", text):
        return text[:7]
    return text


def _numeric(value: Any, count_like: bool = False) -> float:
    if value is None:
        return float("nan")
    try:
        if pd.isna(value):
            return float("nan")
    except (TypeError, ValueError):
        pass
    text = _plain(value).replace("R$", "").replace("$", "").replace("%", "")
    text = re.sub(r"\s+", "", text)
    if not text:
        return float("nan")
    if count_like and re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+", text):
        text = text.replace(".", "")
    elif count_like and re.fullmatch(r"-?\d{1,3}(?:,\d{3})+", text):
        text = text.replace(",", "")
    elif "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        result = float(text)
    except ValueError:
        return float("nan")
    return result if math.isfinite(result) else float("nan")


def read_uploaded_report(file_bytes: bytes, filename: str) -> pd.DataFrame:
    """Read a CSV or Excel report without making network calls."""
    suffix = str(filename).rsplit(".", 1)[-1].casefold() if "." in str(filename) else ""
    try:
        if suffix == "csv":
            return pd.read_csv(io.BytesIO(file_bytes), sep=None, engine="python")
        if suffix == "xlsx":
            return pd.read_excel(io.BytesIO(file_bytes))
    except Exception as exc:
        raise SuggestionDataError(f"Não foi possível ler o arquivo: {exc}") from exc
    raise SuggestionDataError("Use um arquivo CSV ou Excel (.xlsx).")


def template_csv(columns: tuple[str, ...]) -> bytes:
    """Return an empty CSV template with canonical column names."""
    return pd.DataFrame(columns=columns).to_csv(index=False).encode("utf-8-sig")


def _check_columns(frame: pd.DataFrame, required: tuple[str, ...], report_name: str) -> None:
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise SuggestionDataError(
            f"O relatório de {report_name} não contém as colunas obrigatórias: "
            + ", ".join(missing)
            + ". Baixe o modelo nesta página para ver o formato esperado."
        )


def _clean_base(frame: pd.DataFrame, required: tuple[str, ...], report_name: str) -> tuple[pd.DataFrame, list[str]]:
    if not isinstance(frame, pd.DataFrame):
        raise SuggestionDataError(f"O relatório de {report_name} precisa ser uma tabela.")
    table = frame.copy()
    table.columns = [str(column).strip().casefold() for column in table.columns]
    _check_columns(table, required, report_name)

    warnings: list[str] = []
    table["mes"] = table["mes"].map(_month)
    table["plataforma"] = table["plataforma"].map(normalize_platform)
    table["produto"] = table["produto"].map(_plain)
    table["_produto_key"] = table["produto"].map(_key)

    valid_month = table["mes"].str.fullmatch(r"\d{4}-(0[1-9]|1[0-2])")
    valid_rows = valid_month & table["plataforma"].ne("") & table["_produto_key"].ne("")
    invalid_count = int((~valid_rows).sum())
    if invalid_count:
        warnings.append(
            f"{invalid_count} linha(s) ignorada(s): confira mes (AAAA-MM), plataforma e nome do produto."
        )
    table = table.loc[valid_rows].copy()
    return table, warnings


def normalize_trend_report(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Validate market trend signals from a user-supplied authorized source."""
    table, warnings = _clean_base(frame, TREND_REQUIRED_COLUMNS, "tendências")
    for column in ("categoria", "fonte", "url_fonte"):
        if column not in table:
            table[column] = ""
        table[column] = table[column].map(_plain)
    for column in ("preco_brl", "vendas_30d", "crescimento_pct", "ofertas_concorrentes"):
        if column not in table:
            table[column] = float("nan")
        table[column] = table[column].map(
            lambda value: _numeric(value, count_like=column in {"vendas_30d", "ofertas_concorrentes"})
        )
    invalid_sales = table["vendas_30d"].isna() | table["vendas_30d"].lt(0)
    invalid_sales_count = int(invalid_sales.sum())
    if invalid_sales_count:
        warnings.append(f"{invalid_sales_count} linha(s) sem vendas_30d válido(s) foram ignoradas.")
    table = table.loc[~invalid_sales].copy()
    if table.empty:
        raise SuggestionDataError("Não há linhas válidas com vendas_30d numéricas e não negativas.")

    duplicate_mask = table.duplicated(["mes", "plataforma", "_produto_key"], keep="last")
    duplicates = int(duplicate_mask.sum())
    if duplicates:
        warnings.append(f"{duplicates} oportunidade(s) duplicada(s) removida(s); foi mantida a última linha do arquivo.")
        table = table.loc[~duplicate_mask].copy()
    return table.reset_index(drop=True), warnings


def normalize_performance_report(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Validate the user's monthly affiliate clicks, orders, and commission."""
    table, warnings = _clean_base(frame, PERFORMANCE_REQUIRED_COLUMNS, "desempenho de afiliados")
    for column in ("cliques", "pedidos", "comissao_brl"):
        table[column] = table[column].map(
            lambda value: _numeric(value, count_like=column in {"cliques", "pedidos"})
        )
    metric_values = table[["cliques", "pedidos", "comissao_brl"]]
    valid_metrics = metric_values.notna().all(axis=1) & metric_values.ge(0).all(axis=1)
    invalid_count = int((~valid_metrics).sum())
    if invalid_count:
        warnings.append(f"{invalid_count} linha(s) de desempenho ignorada(s): cliques, pedidos e comissão devem ser números não negativos.")
    table = table.loc[valid_metrics].copy()
    table["cliques"] = table["cliques"].astype(float)
    table["pedidos"] = table["pedidos"].astype(float)
    table["comissao_brl"] = table["comissao_brl"].astype(float)
    if table.empty:
        raise SuggestionDataError("Não há linhas mensais válidas no relatório de afiliados.")

    # Multiple line items for the same exact product/month are aggregated. The UI
    # warns that repeated full-period exports should not be loaded twice.
    table = table.groupby(["mes", "plataforma", "_produto_key"], as_index=False).agg(
        produto=("produto", "first"),
        cliques=("cliques", "sum"),
        pedidos=("pedidos", "sum"),
        comissao_brl=("comissao_brl", "sum"),
    )
    return table.reset_index(drop=True), warnings


def _relative_percentile(values: pd.Series, higher_is_better: bool = True) -> pd.Series:
    numbers = pd.to_numeric(values, errors="coerce")
    valid = numbers.notna()
    result = pd.Series(float("nan"), index=values.index, dtype=float)
    count = int(valid.sum())
    if count == 0:
        return result
    if count == 1:
        result.loc[valid] = 50.0
        return result
    ranks = numbers.loc[valid].rank(method="average", ascending=True)
    if higher_is_better:
        percentile = (ranks - 1) / (count - 1) * 100
    else:
        percentile = (count - ranks) / (count - 1) * 100
    result.loc[valid] = percentile
    return result


def rank_opportunities(
    trends: pd.DataFrame,
    performance: pd.DataFrame | None = None,
    month: str | None = None,
    limit: int = 10,
) -> pd.DataFrame:
    """Rank trend candidates and join exact monthly affiliate metrics by platform/name."""
    if trends.empty:
        return pd.DataFrame()
    table = trends.copy()
    if month:
        table = table.loc[table["mes"].eq(month)].copy()
    if table.empty:
        return table

    keys = ["mes", "plataforma", "_produto_key"]
    if performance is not None and not performance.empty:
        affiliate = performance.loc[performance["mes"].eq(month)].copy() if month else performance.copy()
        affiliate = affiliate.drop_duplicates(keys, keep="last").copy()
        affiliate["dados_afiliado_mes"] = True
        table = table.merge(
            affiliate[keys + ["cliques", "pedidos", "comissao_brl", "dados_afiliado_mes"]],
            on=keys,
            how="left",
            validate="many_to_one",
        )
    else:
        table["cliques"] = float("nan")
        table["pedidos"] = float("nan")
        table["comissao_brl"] = float("nan")
        table["dados_afiliado_mes"] = False
    table["dados_afiliado_mes"] = table["dados_afiliado_mes"].fillna(False).astype(bool)

    for column in ("cliques", "pedidos", "comissao_brl"):
        table[column] = pd.to_numeric(table[column], errors="coerce")
    table["conversao_pct"] = (table["pedidos"] / table["cliques"] * 100).where(table["cliques"].gt(0))
    table["comissao_por_clique"] = (table["comissao_brl"] / table["cliques"]).where(table["cliques"].gt(0))

    grouped = table.groupby("plataforma", sort=False)
    table["_sales_pct"] = grouped["vendas_30d"].transform(_relative_percentile)
    table["_growth_pct"] = grouped["crescimento_pct"].transform(_relative_percentile)
    table["_competition_pct"] = grouped["ofertas_concorrentes"].transform(
        lambda values: _relative_percentile(values, higher_is_better=False)
    )

    score_values = []
    for _, row in table.iterrows():
        components = [(row["_sales_pct"], 0.60)]
        if pd.notna(row["_growth_pct"]):
            components.append((row["_growth_pct"], 0.25))
        if pd.notna(row["_competition_pct"]):
            components.append((row["_competition_pct"], 0.15))
        total_weight = sum(weight for value, weight in components if pd.notna(value))
        score_value = sum(value * weight for value, weight in components if pd.notna(value)) / total_weight
        score_values.append(score_value)
    table["indice_tendencia"] = score_values

    table["indice_afiliado"] = float("nan")
    enough_data = table["cliques"].ge(MIN_CLICKS_FOR_RANKING)
    for platform, indexes in table.groupby("plataforma").groups.items():
        eligible = table.loc[indexes].loc[enough_data.loc[indexes]]
        if eligible.empty:
            continue
        conversion_pct = _relative_percentile(eligible["conversao_pct"])
        commission_pct = _relative_percentile(eligible["comissao_por_clique"])
        affiliate_score = conversion_pct.fillna(commission_pct) * 0.70 + commission_pct.fillna(conversion_pct) * 0.30
        table.loc[eligible.index, "indice_afiliado"] = affiliate_score

    has_reliable_affiliate = table["indice_afiliado"].notna()
    table["indice_oportunidade"] = table["indice_tendencia"]
    table.loc[has_reliable_affiliate, "indice_oportunidade"] = (
        table.loc[has_reliable_affiliate, "indice_tendencia"] * 0.70
        + table.loc[has_reliable_affiliate, "indice_afiliado"] * 0.30
    )
    table["confianca"] = "Sem correspondência no relatório de afiliados"
    table.loc[table["dados_afiliado_mes"], "confianca"] = "Relatório do mês; sem cliques registrados"
    has_clicks = table["cliques"].gt(0)
    table.loc[has_clicks & ~enough_data, "confianca"] = "Poucos cliques; tendência priorizada"
    table.loc[enough_data, "confianca"] = "Sinal afiliado com pelo menos 10 cliques"
    table.loc[table["cliques"].ge(30), "confianca"] = "Mais dados próprios (30+ cliques)"

    table["cliques"] = table["cliques"].fillna(0).astype(int)
    table["pedidos"] = table["pedidos"].fillna(0).astype(int)
    table["comissao_brl"] = table["comissao_brl"].fillna(0.0).round(2)
    table["conversao_pct"] = table["conversao_pct"].round(2)
    table["comissao_por_clique"] = table["comissao_por_clique"].round(2)
    table["indice_tendencia"] = table["indice_tendencia"].round(1)
    table["indice_afiliado"] = table["indice_afiliado"].round(1)
    table["indice_oportunidade"] = table["indice_oportunidade"].round(1)

    display_columns = [
        "mes",
        "plataforma",
        "produto",
        "categoria",
        "preco_brl",
        "vendas_30d",
        "crescimento_pct",
        "ofertas_concorrentes",
        "cliques",
        "pedidos",
        "conversao_pct",
        "comissao_brl",
        "comissao_por_clique",
        "indice_tendencia",
        "indice_afiliado",
        "indice_oportunidade",
        "dados_afiliado_mes",
        "confianca",
        "fonte",
        "url_fonte",
    ]
    for column in display_columns:
        if column not in table:
            table[column] = float("nan") if column in {"preco_brl", "crescimento_pct", "ofertas_concorrentes"} else ""
    return sort_ranked_opportunities(table[display_columns], limit=limit)
