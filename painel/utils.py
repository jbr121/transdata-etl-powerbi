from datetime import date, timedelta
from typing import Any


def optional_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def filter_sql(
    table_alias: str,
    date_expression: str,
    operator_id: str | None,
    start_date: str | None,
    end_date: str | None,
    product_id: str | None = None,
) -> tuple[str, dict[str, str]]:
    clauses: list[str] = []
    params: dict[str, str] = {}
    if operator_id:
        clauses.append(f"{table_alias}.operatorid = :operator_id")
        params["operator_id"] = operator_id
    if start_date:
        clauses.append(f"{date_expression} >= :start_date")
        params["start_date"] = start_date
    if end_date:
        next_day = (date.fromisoformat(end_date) + timedelta(days=1)).isoformat()
        clauses.append(f"{date_expression} < :end_date_exclusive")
        params["end_date_exclusive"] = next_day
    if product_id:
        clauses.append(f"{table_alias}.ProdutoID = :product_id")
        params["product_id"] = product_id
    return (" AND " + " AND ".join(clauses)) if clauses else "", params


def bounded_int(value: str | None, default: int, minimum: int, maximum: int) -> int:
    try:
        return max(minimum, min(int(value or default), maximum))
    except ValueError:
        return default


def safe_next_url(value: str | None, fallback: str) -> str:
    """Accepts only local relative paths, blocking open redirects."""
    candidate = (value or "").strip()
    if not candidate.startswith("/") or candidate.startswith("//"):
        return fallback
    if "\\" in candidate or "://" in candidate:
        return fallback
    return candidate


def format_card(card_serial: Any) -> str:
    value = str(card_serial or "").strip()
    if value.endswith(".0"):
        value = value[:-2]
    return value or "Sem numero"


def event_ts_sql(alias: str = "a") -> str:
    return (
        f"STR_TO_DATE(LEFT(REPLACE(COALESCE(NULLIF({alias}.`Data`, ''), {alias}.DataMov), "
        f"'T', ' '), 19), '%Y-%m-%d %H:%i:%s')"
    )


def access_date_sql(alias: str = "a") -> str:
    """Data do evento de bilhetagem (Data real, com fallback para DataMov)."""
    return f"COALESCE(NULLIF({alias}.`Data`, ''), {alias}.DataMov)"
