"""
Painel interno de consulta para os dados Transdata.

O painel apenas lê o MySQL alimentado por main.py. Não expõe a API Transdata
nem dados pessoais de estudantes.
"""

import logging
import os
import sys
from datetime import date, timedelta
from logging.handlers import RotatingFileHandler
from time import monotonic
from typing import Any

from dotenv import load_dotenv
from flask import Flask, render_template, request
from sqlalchemy import create_engine, text
from waitress import serve

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(BASE_DIR, "logs")

load_dotenv(os.path.join(BASE_DIR, ".env"))

DB_URI = os.getenv("DB_URI", "").strip()
HOST = os.getenv("DASHBOARD_HOST", "0.0.0.0").strip()
PORT = int(os.getenv("DASHBOARD_PORT", "5050"))
CACHE_SECONDS = 60


app = Flask(__name__)

logger = logging.getLogger("transdata_dashboard")
_engine = None
_dashboard_cache: dict[tuple[str | None, ...], tuple[float, dict[str, Any]]] = {}
_anomaly_cache: dict[tuple[str | int | None, ...], tuple[float, dict[str, Any]]] = {}

READ_INDEXES = (
    # Dados vindos do pandas são TEXT; os prefixos evitam exceder 3072 bytes no MySQL.
    ("tb_acessos", "idx_access_operator_date", "operatorid(20), DataMov(19)"),
    ("tb_acessos", "idx_access_operator_product", "operatorid(20), ProdutoID"),
    ("tb_viagens", "idx_trip_operator_date", "operatorid(20), DataInicio(19)"),
    ("tb_produtos", "idx_product_operator_product", "operatorid(20), ProdutoID"),
    ("tb_familias", "idx_family_operator_family", "operatorid(20), FamiliaID"),
)


def configure_logging() -> None:
    os.makedirs(LOG_DIR, exist_ok=True)
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    handler = RotatingFileHandler(
        os.path.join(LOG_DIR, "dashboard.log"),
        maxBytes=1_000_000,
        backupCount=5,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    logger.addHandler(handler)


def db_engine():
    global _engine
    if not DB_URI.startswith("mysql"):
        raise RuntimeError("DB_URI ausente ou inválida no .env.")
    if _engine is None:
        _engine = create_engine(DB_URI, pool_pre_ping=True)
    return _engine


def ensure_read_indexes() -> None:
    """Creates non-unique indexes once without delaying the panel if MySQL is busy."""
    with db_engine().begin() as conn:
        for table, index_name, columns in READ_INDEXES:
            indexes = conn.execute(text(f"SHOW INDEX FROM `{table}`")).mappings().all()
            if any(index_data["Key_name"] == index_name for index_data in indexes):
                continue
            try:
                conn.execute(text(f"CREATE INDEX `{index_name}` ON `{table}` ({columns})"))
                logger.info("Indice de leitura criado: %s.%s", table, index_name)
            except Exception:
                logger.warning(
                    "Indice %s.%s não criado agora porque o MySQL está ocupado.",
                    table,
                    index_name,
                )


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
        clauses.append(f"{date_expression} < DATE_ADD(:end_date, INTERVAL 1 DAY)")
        params["end_date"] = end_date
    if product_id:
        clauses.append(f"{table_alias}.ProdutoID = :product_id")
        params["product_id"] = product_id
    return (" AND " + " AND ".join(clauses)) if clauses else "", params


def query_dashboard(filters: dict[str, str | None]) -> dict[str, Any]:
    """Returns aggregated, non-personal data for the internal dashboard."""
    trips_available = not (filters["family_id"] or filters["product_id"])
    access_date = "a.DataMov"
    access_filter, access_params = filter_sql(
        "a",
        access_date,
        filters["operator_id"],
        filters["start_date"],
        filters["end_date"],
        filters["product_id"],
    )
    trip_filter, trip_params = filter_sql(
        "v", "v.DataInicio", filters["operator_id"], filters["start_date"], filters["end_date"]
    )

    if filters["family_id"]:
        access_filter += (
            " AND EXISTS ("
            "SELECT 1 FROM tb_produtos fp "
            "WHERE fp.operatorid = a.operatorid "
            "AND fp.ProdutoID = a.ProdutoID "
            "AND fp.FamiliaID = :family_id)"
        )
        access_params["family_id"] = filters["family_id"]

    with db_engine().connect() as conn:
        operators = conn.execute(
            text(
                """
                SELECT DISTINCT operatorid, operator_nome
                FROM tb_acessos
                WHERE operatorid IS NOT NULL
                ORDER BY operator_nome
                """
            )
        ).mappings().all()

        families = conn.execute(
            text(
                """
                SELECT p.FamiliaID AS id, MAX(f.Descricao) AS name
                FROM tb_acessos a
                INNER JOIN tb_produtos p
                    ON p.operatorid = a.operatorid AND p.ProdutoID = a.ProdutoID
                LEFT JOIN tb_familias f
                    ON f.operatorid = p.operatorid AND f.FamiliaID = p.FamiliaID
                WHERE p.FamiliaID IS NOT NULL
                GROUP BY p.FamiliaID
                ORDER BY name
                """
            )
        ).mappings().all()

        products = conn.execute(
            text(
                """
                SELECT a.ProdutoID AS id, MAX(p.Descricao) AS name
                FROM tb_acessos a
                LEFT JOIN tb_produtos p
                    ON p.operatorid = a.operatorid AND p.ProdutoID = a.ProdutoID
                WHERE a.ProdutoID IS NOT NULL
                GROUP BY a.ProdutoID
                ORDER BY name
                """
            )
        ).mappings().all()

        metrics = conn.execute(
            text(
                f"""
                SELECT
                    COUNT(*) AS transactions,
                    COALESCE(SUM(a.ValorUsado), 0) AS used_value,
                    COUNT(DISTINCT a.operatorid) AS active_operators
                FROM tb_acessos a
                WHERE 1=1 {access_filter}
                """
            ),
            access_params,
        ).mappings().one()

        trips = None
        if trips_available:
            trips = conn.execute(
                text(
                    f"""
                    SELECT COUNT(*) AS trips
                    FROM tb_viagens v
                    WHERE 1=1 {trip_filter}
                    """
                ),
                trip_params,
            ).scalar_one()

        daily = conn.execute(
            text(
                f"""
                SELECT
                    DATE({access_date}) AS day,
                    COUNT(*) AS total,
                    COALESCE(SUM(a.ValorUsado), 0) AS used_value
                FROM tb_acessos a
                WHERE 1=1 {access_filter}
                GROUP BY DATE({access_date})
                ORDER BY day
                """
            ),
            access_params,
        ).mappings().all()

        top_products = conn.execute(
            text(
                f"""
                SELECT
                    COALESCE(NULLIF(p.Descricao, ''), CONCAT('Produto ', a.ProdutoID)) AS name,
                    COUNT(*) AS total,
                    COALESCE(SUM(a.ValorUsado), 0) AS used_value
                FROM tb_acessos a
                LEFT JOIN tb_produtos p
                    ON p.operatorid = a.operatorid AND p.ProdutoID = a.ProdutoID
                WHERE 1=1 {access_filter}
                GROUP BY a.ProdutoID, p.Descricao
                ORDER BY total DESC
                LIMIT 10
                """
            ),
            access_params,
        ).mappings().all()

        access_by_operator = conn.execute(
            text(
                f"""
                SELECT
                    a.operatorid,
                    COALESCE(a.operator_nome, a.operatorid) AS name,
                    COUNT(*) AS transactions,
                    COALESCE(SUM(a.ValorUsado), 0) AS used_value
                FROM tb_acessos a
                WHERE 1=1 {access_filter}
                GROUP BY a.operatorid, a.operator_nome
                ORDER BY transactions DESC
                """
            ),
            access_params,
        ).mappings().all()

        trips_by_operator = []
        if trips_available:
            trips_by_operator = conn.execute(
                text(
                    f"""
                    SELECT v.operatorid, COUNT(*) AS trips
                    FROM tb_viagens v
                    WHERE 1=1 {trip_filter}
                    GROUP BY v.operatorid
                    """
                ),
                trip_params,
            ).mappings().all()

        by_operator = conn.execute(
            text(
                f"""
                SELECT COALESCE(a.operator_nome, a.operatorid) AS name, COUNT(*) AS total
                FROM tb_acessos a
                WHERE 1=1 {access_filter}
                GROUP BY a.operatorid, a.operator_nome
                ORDER BY total DESC
                """
            ),
            access_params,
        ).mappings().all()

        card_types = conn.execute(
            text(
                f"""
                SELECT
                    COALESCE(NULLIF(f.Descricao, ''), NULLIF(p.Descricao, ''), 'Nao identificado') AS name,
                    COUNT(*) AS total
                FROM tb_acessos a
                LEFT JOIN tb_produtos p
                    ON p.operatorid = a.operatorid AND p.ProdutoID = a.ProdutoID
                LEFT JOIN tb_familias f
                    ON f.operatorid = a.operatorid AND f.FamiliaID = p.FamiliaID
                WHERE 1=1 {access_filter}
                GROUP BY name
                ORDER BY total DESC
                LIMIT 8
                """
            ),
            access_params,
        ).mappings().all()

    trips_lookup = {row["operatorid"]: row["trips"] for row in trips_by_operator}
    summary_by_operator = [
        {**dict(row), "trips": trips_lookup.get(row["operatorid"], 0)}
        for row in access_by_operator
    ]
    card_total = sum(row["total"] for row in card_types) or 1
    card_types = [
        {**dict(row), "percentage": round(row["total"] / card_total * 100, 1)}
        for row in card_types
    ]

    return {
        "operators": operators,
        "families": families,
        "products": products,
        "metrics": {**dict(metrics), "trips": trips},
        "trips_available": trips_available,
        "daily": daily,
        "by_operator": by_operator,
        "card_types": card_types,
        "top_products": top_products,
        "summary_by_operator": summary_by_operator,
    }


def bounded_int(value: str | None, default: int, minimum: int, maximum: int) -> int:
    """Returns a user-provided integer constrained to a safe operational range."""
    try:
        return max(minimum, min(int(value or default), maximum))
    except ValueError:
        return default


def format_card(card_serial: Any) -> str:
    """Normalizes the physical card number for internal display."""
    value = str(card_serial or "").strip()
    if value.endswith(".0"):
        value = value[:-2]
    return value or "Sem numero"


def query_card_alerts(filters: dict[str, str | int | None], family_id: int) -> dict[str, Any]:
    """Returns operational alerts for a card family (e.g. Escolar, Gratuitos)."""
    where = ["p.FamiliaID = :family_id", "a.NumSerie IS NOT NULL", "a.`Data` IS NOT NULL"]
    params: dict[str, str | int] = {
        "family_id": family_id,
        "start_hour": filters["start_hour"],
        "end_hour": filters["end_hour"],
        "rapid_seconds": int(filters["rapid_minutes"]) * 60,
        "daily_limit": filters["daily_limit"],
    }
    if filters["operator_id"]:
        where.append("a.operatorid = :operator_id")
        params["operator_id"] = str(filters["operator_id"])
    if filters["start_date"]:
        where.append("a.`Data` >= CONCAT(:start_date, 'T00:00:00')")
        params["start_date"] = str(filters["start_date"])
    if filters["end_date"]:
        where.append("a.`Data` < CONCAT(DATE_ADD(:end_date, INTERVAL 1 DAY), 'T00:00:00')")
        params["end_date"] = str(filters["end_date"])

    base_cte = f"""
        WITH card_access AS (
            SELECT
                a.NumSerie AS card_serial,
                a.`Data` AS event_time,
                COALESCE(a.operator_nome, a.operatorid) AS operator_name,
                COALESCE(NULLIF(p.Descricao, ''), CONCAT('Produto ', a.ProdutoID)) AS product_name,
                STR_TO_DATE(LEFT(REPLACE(a.`Data`, 'T', ' '), 19), '%Y-%m-%d %H:%i:%s') AS event_ts
            FROM tb_acessos a
            INNER JOIN tb_produtos p
                ON p.operatorid = a.operatorid AND p.ProdutoID = a.ProdutoID
            WHERE {' AND '.join(where)}
        )
    """

    queries = {
        "out_of_hours": f"""
            {base_cte}
            SELECT card_serial, event_time, operator_name, product_name,
                   HOUR(event_ts) AS event_hour, COUNT(*) OVER() AS total_alerts
            FROM card_access
            WHERE event_ts IS NOT NULL
              AND (HOUR(event_ts) < :start_hour OR HOUR(event_ts) > :end_hour)
            ORDER BY event_ts DESC
            LIMIT 100
        """,
        "weekend": f"""
            {base_cte}
            SELECT card_serial, event_time, operator_name, product_name,
                   DAYNAME(event_ts) AS weekday_name, COUNT(*) OVER() AS total_alerts
            FROM card_access
            WHERE event_ts IS NOT NULL AND DAYOFWEEK(event_ts) IN (1, 7)
            ORDER BY event_ts DESC
            LIMIT 100
        """,
        "rapid_repeat": f"""
            {base_cte},
            sequenced AS (
                SELECT *,
                    LAG(event_ts) OVER (PARTITION BY card_serial ORDER BY event_ts) AS previous_event
                FROM card_access
                WHERE event_ts IS NOT NULL
            )
            SELECT card_serial, event_time, previous_event, operator_name, product_name,
                   TIMESTAMPDIFF(SECOND, previous_event, event_ts) AS gap_seconds,
                   COUNT(*) OVER() AS total_alerts
            FROM sequenced
            WHERE previous_event IS NOT NULL
              AND TIMESTAMPDIFF(SECOND, previous_event, event_ts) BETWEEN 0 AND :rapid_seconds
            ORDER BY event_ts DESC
            LIMIT 100
        """,
        "high_volume": f"""
            {base_cte},
            daily_volume AS (
                SELECT
                    card_serial,
                    DATE(event_ts) AS event_day,
                    MAX(operator_name) AS operator_name,
                    MAX(product_name) AS product_name,
                    COUNT(*) AS validations
                FROM card_access
                WHERE event_ts IS NOT NULL
                GROUP BY card_serial, DATE(event_ts)
                HAVING COUNT(*) >= :daily_limit
            )
            SELECT *, COUNT(*) OVER() AS total_alerts
            FROM daily_volume
            ORDER BY validations DESC, event_day DESC
            LIMIT 100
        """,
    }

    with db_engine().connect() as conn:
        operators = conn.execute(
            text(
                """
                SELECT DISTINCT operatorid, operator_nome
                FROM tb_acessos
                WHERE operatorid IS NOT NULL
                ORDER BY operator_nome
                """
            )
        ).mappings().all()
        alert_rows = {
            name: [dict(row) for row in conn.execute(text(query), params).mappings().all()]
            for name, query in queries.items()
        }

    totals = {
        name: int(rows[0]["total_alerts"]) if rows else 0
        for name, rows in alert_rows.items()
    }
    for rows in alert_rows.values():
        for row in rows:
            row["card"] = format_card(row.pop("card_serial", None))
            row.pop("total_alerts", None)

    return {"operators": operators, "alerts": alert_rows, "totals": totals}


@app.get("/")
def dashboard():
    filters = {
        "operator_id": request.args.get("operator_id") or None,
        "start_date": optional_date(request.args.get("start_date")),
        "end_date": optional_date(request.args.get("end_date")),
        "family_id": request.args.get("family_id") or None,
        "product_id": request.args.get("product_id") or None,
    }
    cache_key = tuple(filters.values())
    try:
        cached = _dashboard_cache.get(cache_key)
        if cached and monotonic() - cached[0] < CACHE_SECONDS:
            data = cached[1]
        else:
            data = query_dashboard(filters)
            _dashboard_cache[cache_key] = (monotonic(), data)
    except Exception as exc:
        logger.exception("Erro ao consultar dashboard")
        return render_template("error.html", message=f"Não foi possível consultar o MySQL: {exc}"), 500
    return render_template("dashboard.html", filters=filters, **data)


CARD_REVIEWS = {
    "estudante": {
        "family_id": 3,
        "title": "Alertas de cartões estudantis",
        "subtitle": "Indícios de uso indevido do cartão Escolar para análise humana.",
        "eyebrow": "REVISÃO ESTUDANTIL",
        "endpoint": "student_card_review",
    },
    "idoso": {
        "family_id": 5,
        "title": "Alertas de cartões de idoso",
        "subtitle": "Indícios de uso indevido do cartão Gratuito (idoso) para análise humana.",
        "eyebrow": "REVISÃO IDOSO",
        "endpoint": "elderly_card_review",
    },
}


def render_card_review(kind: str):
    review = CARD_REVIEWS[kind]
    today = date.today()
    filters: dict[str, str | int | None] = {
        "operator_id": request.args.get("operator_id") or None,
        "start_date": optional_date(request.args.get("start_date"))
        or (today - timedelta(days=7)).isoformat(),
        "end_date": optional_date(request.args.get("end_date")) or today.isoformat(),
        "start_hour": bounded_int(request.args.get("start_hour"), 5, 0, 23),
        "end_hour": bounded_int(request.args.get("end_hour"), 23, 0, 23),
        "rapid_minutes": bounded_int(request.args.get("rapid_minutes"), 5, 1, 60),
        "daily_limit": bounded_int(request.args.get("daily_limit"), 8, 2, 50),
    }
    cache_key = (kind, *filters.values())
    try:
        cached = _anomaly_cache.get(cache_key)
        if cached and monotonic() - cached[0] < CACHE_SECONDS:
            data = cached[1]
        else:
            data = query_card_alerts(filters, review["family_id"])
            _anomaly_cache[cache_key] = (monotonic(), data)
    except Exception as exc:
        logger.exception("Erro ao consultar alertas de cartoes %s", kind)
        return render_template("error.html", message=f"Não foi possível consultar os alertas: {exc}"), 500
    return render_template("card_review.html", filters=filters, review=review, **data)


@app.get("/revisao-cartao-estudante")
def student_card_review():
    return render_card_review("estudante")


@app.get("/revisao-cartao-idoso")
def elderly_card_review():
    return render_card_review("idoso")


def main() -> None:
    configure_logging()
    if not DB_URI.startswith("mysql"):
        logger.error("DB_URI ausente ou inválida no .env.")
        print("ERRO: Defina DB_URI no .env.")
        sys.exit(1)
    ensure_read_indexes()
    logger.info("Painel iniciado em http://%s:%s", HOST, PORT)
    serve(app, host=HOST, port=PORT, threads=4)


if __name__ == "__main__":
    main()
