import pandas as pd

from maintenance_agent import diagnose_catalog, repair_catalog_frame


def test_repairs_missing_safety_columns_conservatively_and_keeps_rows():
    source = pd.DataFrame({"nome": ["Produto"], "link": ["https://example.test/p"]})

    repaired, actions = repair_catalog_frame(source)

    assert len(repaired) == 1
    assert repaired.loc[0, "id"] > 0
    assert repaired.loc[0, "ativo"] == False
    assert repaired.loc[0, "aprovado_publicacao"] == False
    assert repaired.loc[0, "status_publicacao"] == "revisar"
    assert repaired.loc[0, "link"] == "https://example.test/p"
    assert len(actions) == 9  # Eight conservative columns plus the generated ID.
    assert list(source.columns) == ["nome", "link"]


def test_repairs_duplicate_and_invalid_ids_without_changing_valid_approvals():
    source = pd.DataFrame({
        "id": [7, 7, "not-an-id"],
        "nome": ["A", "B", "C"],
        "link": ["https://a.test", "https://b.test", "https://c.test"],
        "ativo": [True, True, True],
        "aprovado_publicacao": [True, False, True],
        "status_publicacao": ["pronto", "pronto", "pronto"],
        "telegram_status": ["pendente"] * 3,
        "telegram_message_id": [""] * 3,
        "pinterest_status": ["pendente"] * 3,
        "pinterest_pin_id": [""] * 3,
    })

    repaired, actions = repair_catalog_frame(source)

    assert repaired["id"].is_unique
    assert repaired["id"].gt(0).all()
    assert repaired.loc[0, "id"] == 7
    assert repaired["aprovado_publicacao"].tolist() == [True, False, True]
    assert any("identificador(es)" in action for action in actions)


def test_marks_sent_record_without_receipt_for_review_but_preserves_receipted_record():
    source = pd.DataFrame({
        "id": [1, 2],
        "nome": ["A", "B"],
        "link": ["https://a.test", "https://b.test"],
        "ativo": [True, True],
        "aprovado_publicacao": [True, True],
        "status_publicacao": ["enviado", "enviado"],
        "telegram_status": ["pendente", "enviado"],
        "telegram_message_id": ["", "12345"],
        "pinterest_status": ["pendente", "pendente"],
        "pinterest_pin_id": ["", ""],
    })

    repaired, actions = repair_catalog_frame(source)

    assert repaired["status_publicacao"].tolist() == ["revisar", "enviado"]
    assert any("nenhuma será reenviada" in action for action in actions)
    assert repaired["aprovado_publicacao"].tolist() == [True, True]


def test_diagnostics_show_only_presence_and_never_secret_values():
    frame, _ = repair_catalog_frame(pd.DataFrame(columns=["id", "nome", "link"]))

    checks = diagnose_catalog(frame, github_token_present=True)
    rendered = " ".join(check["detail"] for check in checks)

    assert any(check["name"] == "Configuração GitHub" for check in checks)
    assert "valor nunca é exibido" in rendered
    assert "super-secret-token" not in rendered
    assert all(check["status"] in {"success", "warning", "error"} for check in checks)


def test_diagnostics_report_github_load_errors_without_exception_details():
    frame, _ = repair_catalog_frame(pd.DataFrame(columns=["id", "nome", "link"]))

    checks = diagnose_catalog(
        frame,
        github_token_present=True,
        github_load_error="ConnectionError",
    )

    github_check = next(check for check in checks if check["name"] == "Conexão com o catálogo GitHub")
    assert github_check["status"] == "warning"
    assert "ConnectionError" in github_check["detail"]


def test_reassigns_fractional_ids_instead_of_truncating_them():
    source = pd.DataFrame({
        "id": [1, 1.5],
        "nome": ["A", "B"],
        "link": ["https://a.test", "https://b.test"],
    })

    repaired, actions = repair_catalog_frame(source)

    assert repaired["id"].tolist() == [1, 2]
    assert any("identificador(es)" in action for action in actions)
