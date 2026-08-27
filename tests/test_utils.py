"""Testes unitários do painel (sem MySQL)."""

from painel.queries import configured_operators
from painel.pdf_export import build_review_pdf
from painel.reviews import build_risk_ranking
from painel.utils import bounded_int, format_card, optional_date, safe_next_url


def test_format_card_strips_float_suffix():
    assert format_card(12345.0) == "12345"
    assert format_card("67890.0") == "67890"
    assert format_card(None) == "Sem numero"


def test_optional_date_valid():
    assert optional_date("2026-08-27") == "2026-08-27"


def test_optional_date_invalid():
    assert optional_date("invalid") is None
    assert optional_date("") is None


def test_bounded_int_clamps():
    assert bounded_int("999", default=5, minimum=1, maximum=10) == 10
    assert bounded_int("-1", default=5, minimum=1, maximum=10) == 1
    assert bounded_int("abc", default=7, minimum=1, maximum=10) == 7


def test_build_risk_ranking_scores_and_levels():
    alerts = {
        "out_of_hours": [{"card": "111", "operator_name": "Op A"}],
        "high_volume": [{"card": "111", "operator_name": "Op A"}, {"card": "222", "operator_name": "Op B"}],
    }
    weights = {"out_of_hours": 2, "high_volume": 4}
    labels = {"out_of_hours": "Fora", "high_volume": "Volume"}
    ranking = build_risk_ranking(alerts, {}, weights, labels)
    assert ranking[0]["card"] == "111"
    assert ranking[0]["score"] == 6
    assert ranking[0]["level"] == "Medio"
    assert ranking[1]["level"] == "Baixo"


def test_safe_next_url_blocks_open_redirect():
    assert safe_next_url("/operacao", "/") == "/operacao"
    assert safe_next_url("https://evil.example/", "/") == "/"
    assert safe_next_url("//evil.example/phish", "/") == "/"
    assert safe_next_url(None, "/login") == "/login"


def test_build_review_pdf_returns_pdf_bytes():
    payload = {
        "filters": {"start_date": "2026-08-01", "end_date": "2026-08-27"},
        "totals": {"out_of_hours": 3, "weekend": 1},
        "ranking": [
            {"card": "12345", "score": 12, "level": "Alto", "flags": "Fora do horario"},
        ],
    }
    pdf_bytes = build_review_pdf("estudante", payload)
    assert pdf_bytes.startswith(b"%PDF")
    assert len(pdf_bytes) > 200


def test_filter_sql_uses_exclusive_end_date():
    from painel.utils import filter_sql

    clause, params = filter_sql("a", "a.`Data`", None, "2026-08-01", "2026-08-07")
    assert "end_date_exclusive" in params
    assert params["end_date_exclusive"] == "2026-08-08"
    assert params["start_date"] == "2026-08-01"
    assert "DATE_ADD" not in clause


def test_configured_operators_include_itajai():
    operators = configured_operators()
    ids = {item["operatorid"] for item in operators}
    assert {"ITJ-1", "ITJ-2", "ITJ-3"} <= ids
