import json
from io import BytesIO

import pandas as pd
from openpyxl import load_workbook

from spreadsheet_exports import build_exports


def products():
    return pd.DataFrame(
        [
            {"id": 1, "nome": "Café & chá", "preco": "R$ 29,90", "ativo": True},
            {"id": 2, "nome": "Ação de cozinha", "preco": "R$ 15,00", "ativo": False},
        ]
    )


def test_exports_include_four_formats_with_correct_names_and_mime_types():
    exports = build_exports(products())

    assert set(exports) == {"CSV", "Excel", "TSV", "JSON"}
    assert exports["CSV"]["file_name"].endswith(".csv")
    assert exports["Excel"]["file_name"].endswith(".xlsx")
    assert exports["TSV"]["file_name"].endswith(".tsv")
    assert exports["JSON"]["file_name"].endswith(".json")
    assert all(isinstance(item["data"], bytes) and item["data"] for item in exports.values())


def test_exports_archive_legacy_approval_columns_from_all_formats():
    legacy = products().assign(
        market_reviewed=True,
        imagem_autorizada=True,
        epn_promocao_aprovada=True,
        epn_mensageria_aprovada=True,
        aprovado_publicacao=False,
    )
    exports = build_exports(legacy)
    for name in ("CSV", "TSV"):
        table = pd.read_csv(BytesIO(exports[name]["data"]), sep="\t" if name == "TSV" else ",")
        assert "aprovado_publicacao" in table.columns
        assert not {"market_reviewed", "imagem_autorizada", "epn_promocao_aprovada", "epn_mensageria_aprovada"}.intersection(table.columns)
    workbook = load_workbook(BytesIO(exports["Excel"]["data"]), data_only=True)
    assert "market_reviewed" not in [cell.value for cell in workbook["Produtos"][1]]
    records = json.loads(exports["JSON"]["data"].decode("utf-8"))
    assert "aprovado_publicacao" in records[0]
    assert not {"market_reviewed", "imagem_autorizada", "epn_promocao_aprovada", "epn_mensageria_aprovada"}.intersection(records[0])


def test_exports_accept_a_platform_specific_filename_prefix():
    exports = build_exports(products(), filename_prefix="axadinhos_vippe_shopee")

    assert exports["CSV"]["file_name"] == "axadinhos_vippe_shopee.csv"
    assert exports["Excel"]["file_name"] == "axadinhos_vippe_shopee.xlsx"
    assert exports["TSV"]["file_name"] == "axadinhos_vippe_shopee.tsv"
    assert exports["JSON"]["file_name"] == "axadinhos_vippe_shopee.json"


def test_csv_and_tsv_preserve_portuguese_text_and_table_columns():
    exports = build_exports(products())

    csv = pd.read_csv(BytesIO(exports["CSV"]["data"]))
    tsv = pd.read_csv(BytesIO(exports["TSV"]["data"]), sep="\t")
    for table in (csv, tsv):
        assert table.columns.tolist() == ["id", "nome", "preco", "ativo"]
        assert table.loc[0, "nome"] == "Café & chá"
        assert table.loc[1, "nome"] == "Ação de cozinha"


def test_excel_export_has_products_sheet_frozen_header_and_filter():
    exports = build_exports(products())
    workbook = load_workbook(BytesIO(exports["Excel"]["data"]), data_only=True)
    worksheet = workbook["Produtos"]

    assert worksheet.freeze_panes == "A2"
    assert worksheet.auto_filter.ref == "A1:D3"
    assert worksheet.cell(row=1, column=2).value == "nome"
    assert worksheet.cell(row=2, column=2).value == "Café & chá"
    assert worksheet.cell(row=3, column=4).value is False
    assert worksheet.cell(row=1, column=1).fill.fgColor.rgb.endswith("4F46E5")


def test_json_export_is_utf8_records_with_boolean_values():
    exports = build_exports(products())
    records = json.loads(exports["JSON"]["data"].decode("utf-8"))

    assert records[0] == {"id": 1, "nome": "Café & chá", "preco": "R$ 29,90", "ativo": True}
    assert records[1]["ativo"] is False
