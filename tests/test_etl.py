"""Testes do ETL (funções puras)."""

import main


def test_ancora_sql_normalizes_iso():
    assert main._ancora_sql("2026-07-01T00:00:00Z") == "2026-07-01 00:00:00"


def test_extrair_lista_from_dict():
    payload = {"data": [{"id": 1}, {"id": 2}]}
    assert len(main._extrair_lista(payload)) == 2


def test_marcar_operador_adds_fields():
    rows = main.marcar_operador([{"x": 1}], "ITJ-1")
    assert rows[0]["operatorid"] == "ITJ-1"
    assert rows[0]["operator_nome"] == main.OPERADORES["ITJ-1"]
