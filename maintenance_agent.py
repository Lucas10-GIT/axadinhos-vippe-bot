"""Safe, deterministic diagnostics and repairs for the Axadinhos Vippe app.

Repairs operate only on a caller-provided DataFrame copy. This module never
writes files, calls external services, reads secret values, or publishes offers.
"""

from __future__ import annotations

import importlib.util
from typing import Any

import pandas as pd


SAFE_DEFAULTS: dict[str, Any] = {
    "id": 0,
    "nome": "",
    "link": "",
    "ativo": False,
    "aprovado_publicacao": False,
    "status_publicacao": "revisar",
    "telegram_status": "pendente",
    "telegram_message_id": "",
    "pinterest_status": "pendente",
    "pinterest_pin_id": "",
}

CORE_COLUMNS = tuple(SAFE_DEFAULTS)
REQUIRED_DEPENDENCIES = ("pandas", "requests", "streamlit", "openpyxl")


def repair_catalog_frame(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Apply conservative, in-memory repairs and describe each change.

    Missing approval/activity flags default to False. IDs are reassigned only
    when blank, non-numeric, non-positive, or duplicated. An "enviado" status
    without a channel receipt is moved to "revisar" to avoid unsafe retries.
    Product content, affiliate links, valid IDs, and valid approval values are
    otherwise preserved. No remote or disk persistence is performed.
    """
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("O catálogo precisa ser uma tabela pandas.")

    repaired = frame.copy(deep=True)
    actions: list[str] = []

    for column, default in SAFE_DEFAULTS.items():
        if column not in repaired.columns:
            repaired[column] = default
            actions.append(f"Coluna ausente '{column}' adicionada com padrão seguro.")

    numeric_ids = pd.to_numeric(repaired["id"], errors="coerce")
    existing_valid_ids = [
        int(value)
        for value in numeric_ids
        if pd.notna(value) and value > 0 and float(value).is_integer()
    ]
    max_id = max(existing_valid_ids, default=0)
    used: set[int] = set()
    next_id = max_id + 1
    fixed_ids = 0
    for index, raw_id in zip(repaired.index, numeric_ids.tolist()):
        is_valid_integer = pd.notna(raw_id) and raw_id > 0 and float(raw_id).is_integer()
        product_id = int(raw_id) if is_valid_integer else 0
        if product_id <= 0 or product_id in used:
            while next_id in used:
                next_id += 1
            product_id = next_id
            next_id += 1
            fixed_ids += 1
        used.add(product_id)
        repaired.at[index, "id"] = product_id
    if fixed_ids:
        actions.append(f"{fixed_ids} identificador(es) ausente(s), inválido(s) ou duplicado(s) foram corrigidos.")

    message_ids = repaired["telegram_message_id"].fillna("").astype(str).str.strip()
    pin_ids = repaired["pinterest_pin_id"].fillna("").astype(str).str.strip()
    statuses = repaired["status_publicacao"].fillna("").astype(str).str.strip().str.casefold()
    unsafe_sent = statuses.eq("enviado") & message_ids.eq("") & pin_ids.eq("")
    repaired.loc[unsafe_sent, "status_publicacao"] = "revisar"
    if bool(unsafe_sent.any()):
        actions.append(
            f"{int(unsafe_sent.sum())} publicação(ões) sem recibo foram marcadas para revisão; nenhuma será reenviada automaticamente."
        )

    repaired["id"] = pd.to_numeric(repaired["id"], errors="raise").astype("int64")
    return repaired, actions


def diagnose_catalog(
    frame: pd.DataFrame,
    *,
    github_token_present: bool,
    github_load_error: str = "",
) -> list[dict[str, str]]:
    """Return concise checks without reading or returning any secret value."""
    checks: list[dict[str, str]] = []

    if github_load_error:
        checks.append({
            "status": "warning",
            "name": "Conexão com o catálogo GitHub",
            "detail": f"A leitura falhou ({github_load_error}); a tela pode usar o rascunho local desta sessão.",
        })
    elif github_token_present:
        checks.append({
            "status": "success",
            "name": "Configuração GitHub",
            "detail": "O Secret github_token está configurado; o valor nunca é exibido.",
        })
    else:
        checks.append({
            "status": "warning",
            "name": "Configuração GitHub",
            "detail": "github_token não está configurado; salvar o catálogo no GitHub ficará indisponível.",
        })

    missing = [column for column in CORE_COLUMNS if column not in frame.columns]
    if missing:
        checks.append({
            "status": "error",
            "name": "Estrutura do catálogo",
            "detail": "Colunas essenciais ausentes: " + ", ".join(missing) + ".",
        })
    else:
        checks.append({
            "status": "success",
            "name": "Estrutura do catálogo",
            "detail": f"{len(frame)} produto(s); colunas essenciais presentes.",
        })

    if "nome" in frame.columns and "link" in frame.columns:
        incomplete = frame["nome"].fillna("").astype(str).str.strip().eq("") | frame["link"].fillna("").astype(str).str.strip().eq("")
        count = int(incomplete.sum())
        checks.append({
            "status": "warning" if count else "success",
            "name": "Dados dos produtos",
            "detail": f"{count} produto(s) sem nome ou link precisam de revisão manual." if count else "Nomes e links presentes em todos os registros.",
        })

    for dependency in REQUIRED_DEPENDENCIES:
        available = importlib.util.find_spec(dependency) is not None
        checks.append({
            "status": "success" if available else "error",
            "name": f"Dependência: {dependency}",
            "detail": "Disponível." if available else "Não encontrada no ambiente de execução.",
        })

    return checks
