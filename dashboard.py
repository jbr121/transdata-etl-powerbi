"""
Painel interno de consulta para os dados Transdata.

O painel apenas lê o MySQL alimentado por main.py. Não expõe a API Transdata
nem dados pessoais de estudantes.
"""

import csv
import io
import logging
import os
import sqlite3
import sys
from datetime import date, datetime, timedelta
from logging.handlers import RotatingFileHandler
from time import monotonic
from typing import Any

from dotenv import load_dotenv
from flask import Flask, Response, redirect, render_template, request, url_for
from sqlalchemy import create_engine, text
from waitress import serve

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(BASE_DIR, "logs")
DATA_DIR = os.path.join(BASE_DIR, "data")
REVIEW_DB = os.path.join(DATA_DIR, "reviews.sqlite")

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
_ops_cache: dict[tuple[str | None, ...], tuple[float, dict[str, Any]]] = {}

RISK_WEIGHTS = {
    "out_of_hours": 2,
    "weekend": 1,
    "rapid_repeat": 3,
    "high_volume": 4,
    "many_shifts": 3,
    "weekend_only": 4,
}
ALERT_LABELS = {
    "out_of_hours": "Fora do horario",
    "weekend": "Fim de semana",
    "rapid_repeat": "Repeticao rapida",
    "high_volume": "Volume elevado",
    "many_shifts": "Muitos turnos",
    "weekend_only": "So fim de semana",
}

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
    """Normalizes the internal card serial for display."""
    value = str(card_serial or "").strip()
    if value.endswith(".0"):
        value = value[:-2]
    return value or "Sem numero"


def event_ts_sql(alias: str = "a") -> str:
    return (
        f"STR_TO_DATE(LEFT(REPLACE({alias}.`Data`, 'T', ' '), 19), '%Y-%m-%d %H:%i:%s')"
    )


def review_connection() -> sqlite3.Connection:
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(REVIEW_DB)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS card_reviews (
            kind TEXT NOT NULL,
            card TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pendente',
            note TEXT,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (kind, card)
        )
        """
    )
    conn.commit()
    return conn


def load_review_status(kind: str) -> dict[str, str]:
    with review_connection() as conn:
        rows = conn.execute(
            "SELECT card, status FROM card_reviews WHERE kind = ?", (kind,)
        ).fetchall()
    return {card: status for card, status in rows}


def save_review_status(kind: str, card: str, status: str) -> None:
    allowed = {"pendente", "revisado", "ignorado", "suspeito"}
    if status not in allowed:
        status = "pendente"
    with review_connection() as conn:
        conn.execute(
            """
            INSERT INTO card_reviews (kind, card, status, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(kind, card) DO UPDATE SET status = excluded.status, updated_at = excluded.updated_at
            """,
            (kind, card, status, datetime.now().isoformat(timespec="seconds")),
        )
        conn.commit()


def build_risk_ranking(alerts: dict[str, list[dict[str, Any]]], reviews: dict[str, str]) -> list[dict[str, Any]]:
    scores: dict[str, dict[str, Any]] = {}
    for alert_type, rows in alerts.items():
        weight = RISK_WEIGHTS.get(alert_type, 1)
        for row in rows:
            card = row["card"]
            item = scores.setdefault(
                card,
                {
                    "card": card,
                    "score": 0,
                    "flags": set(),
                    "operator_name": row.get("operator_name") or "",
                },
            )
            item["score"] += weight
            item["flags"].add(ALERT_LABELS.get(alert_type, alert_type))
    ranking = sorted(scores.values(), key=lambda item: (-item["score"], item["card"]))[:50]
    for item in ranking:
        item["flags"] = ", ".join(sorted(item["flags"]))
        item["status"] = reviews.get(item["card"], "pendente")
        if item["score"] >= 10:
            item["level"] = "Alto"
        elif item["score"] >= 5:
            item["level"] = "Medio"
        else:
            item["level"] = "Baixo"
    return ranking


def query_card_alerts(filters: dict[str, str | int | None], family_id: int) -> dict[str, Any]:
    """Returns operational alerts for a card family (e.g. Escolar, Gratuitos)."""
    where = ["p.FamiliaID = :family_id", "a.NumSerie IS NOT NULL", "a.`Data` IS NOT NULL"]
    params: dict[str, str | int] = {
        "family_id": family_id,
        "start_hour": filters["start_hour"],
        "end_hour": filters["end_hour"],
        "rapid_seconds": int(filters["rapid_minutes"]) * 60,
        "daily_limit": filters["daily_limit"],
        "shift_limit": filters["shift_limit"],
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
                a.TurnoID AS shift_id,
                a.`Data` AS event_time,
                COALESCE(a.operator_nome, a.operatorid) AS operator_name,
                COALESCE(NULLIF(p.Descricao, ''), CONCAT('Produto ', a.ProdutoID)) AS product_name,
                {event_ts_sql("a")} AS event_ts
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
        "many_shifts": f"""
            {base_cte},
            shift_volume AS (
                SELECT
                    card_serial,
                    DATE(event_ts) AS event_day,
                    MAX(operator_name) AS operator_name,
                    MAX(product_name) AS product_name,
                    COUNT(DISTINCT shift_id) AS shifts
                FROM card_access
                WHERE event_ts IS NOT NULL AND shift_id IS NOT NULL
                GROUP BY card_serial, DATE(event_ts)
                HAVING COUNT(DISTINCT shift_id) >= :shift_limit
            )
            SELECT *, COUNT(*) OVER() AS total_alerts
            FROM shift_volume
            ORDER BY shifts DESC, event_day DESC
            LIMIT 100
        """,
        "weekend_only": f"""
            {base_cte},
            card_stats AS (
                SELECT
                    card_serial,
                    MAX(operator_name) AS operator_name,
                    MAX(product_name) AS product_name,
                    SUM(CASE WHEN DAYOFWEEK(event_ts) IN (1, 7) THEN 1 ELSE 0 END) AS weekend_uses,
                    SUM(CASE WHEN DAYOFWEEK(event_ts) NOT IN (1, 7) THEN 1 ELSE 0 END) AS weekday_uses
                FROM card_access
                WHERE event_ts IS NOT NULL
                GROUP BY card_serial
            )
            SELECT *, COUNT(*) OVER() AS total_alerts
            FROM card_stats
            WHERE weekend_uses > 0 AND weekday_uses = 0
            ORDER BY weekend_uses DESC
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


def query_operations(filters: dict[str, str | None]) -> dict[str, Any]:
    """Returns operational analytics: heatmap, hourly revenue, drops and lines."""
    access_filter, access_params = filter_sql(
        "a", "a.`Data`", filters["operator_id"], filters["start_date"], filters["end_date"]
    )
    ts = event_ts_sql("a")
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
        heatmap = conn.execute(
            text(
                f"""
                SELECT DAYOFWEEK({ts}) AS weekday, HOUR({ts}) AS hour, COUNT(*) AS total
                FROM tb_acessos a
                WHERE {ts} IS NOT NULL {access_filter}
                GROUP BY DAYOFWEEK({ts}), HOUR({ts})
                """
            ),
            access_params,
        ).mappings().all()
        hourly = conn.execute(
            text(
                f"""
                SELECT
                    HOUR({ts}) AS hour,
                    COUNT(*) AS transactions,
                    COALESCE(SUM(a.ValorUsado), 0) AS used_value
                FROM tb_acessos a
                WHERE {ts} IS NOT NULL {access_filter}
                GROUP BY HOUR({ts})
                ORDER BY hour
                """
            ),
            access_params,
        ).mappings().all()
        daily = conn.execute(
            text(
                f"""
                SELECT DATE({ts}) AS day, COUNT(*) AS total
                FROM tb_acessos a
                WHERE {ts} IS NOT NULL {access_filter}
                GROUP BY DATE({ts})
                ORDER BY day
                """
            ),
            access_params,
        ).mappings().all()
        try:
            lines = conn.execute(
                text(
                    f"""
                    SELECT
                        COALESCE(NULLIF(l.Nome, ''), CONCAT('Linha ', t.LinhaID)) AS name,
                        COUNT(*) AS total
                    FROM tb_acessos a
                    INNER JOIN tb_turnos t
                        ON t.operatorid = a.operatorid AND t.TurnoID = a.TurnoID
                    LEFT JOIN tb_linhas l
                        ON l.operatorid = t.operatorid AND l.LinhaID = t.LinhaID
                    WHERE {ts} IS NOT NULL {access_filter}
                    GROUP BY name
                    ORDER BY total DESC
                    LIMIT 12
                    """
                ),
                access_params,
            ).mappings().all()
        except Exception:
            logger.exception("Consulta de linhas indisponivel")
            lines = []

    weekday_names = ["", "Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sab"]
    heat_lookup = {(int(row["weekday"]), int(row["hour"])): int(row["total"]) for row in heatmap}
    heat_max = max(heat_lookup.values(), default=1)
    heat_grid = [
        {
            "label": weekday_names[weekday],
            "cells": [
                {
                    "hour": hour,
                    "total": heat_lookup.get((weekday, hour), 0),
                    "intensity": round(heat_lookup.get((weekday, hour), 0) / heat_max * 100, 1),
                }
                for hour in range(24)
            ],
        }
        for weekday in range(1, 8)
    ]

    daily_rows = [dict(row) for row in daily]
    drops = []
    for index, row in enumerate(daily_rows):
        previous = [item["total"] for item in daily_rows[max(0, index - 7):index]]
        if len(previous) < 3:
            continue
        average = sum(previous) / len(previous)
        if average >= 50 and row["total"] < average * 0.5:
            drops.append(
                {
                    **row,
                    "average": round(average, 0),
                    "drop": round((1 - row["total"] / average) * 100, 1),
                }
            )

    return {
        "operators": operators,
        "heat_grid": heat_grid,
        "hourly": hourly,
        "drops": drops,
        "lines": lines,
    }


def query_health() -> dict[str, Any]:
    """Checks last collected data per operator and today's ETL log."""
    with db_engine().connect() as conn:
        operators = conn.execute(
            text(
                """
                SELECT
                    operatorid,
                    MAX(operator_nome) AS operator_name,
                    MAX(a.`Data`) AS last_event,
                    COUNT(*) AS transactions
                FROM tb_acessos a
                GROUP BY operatorid
                ORDER BY operator_name
                """
            )
        ).mappings().all()
    today_log = os.path.join(LOG_DIR, f"etl_{date.today():%Y%m%d}.log")
    freshness = []
    now = datetime.utcnow()
    for row in operators:
        last_event = str(row["last_event"] or "")
        stale = True
        try:
            parsed = datetime.fromisoformat(last_event.replace("Z", "+00:00")).replace(tzinfo=None)
            stale = (now - parsed).days >= 2
        except ValueError:
            parsed = None
        freshness.append({**dict(row), "stale": stale, "parsed": parsed})
    return {
        "operators": freshness,
        "etl_log_exists": os.path.isfile(today_log),
        "etl_log_name": os.path.basename(today_log),
        "checked_at": datetime.now().isoformat(timespec="seconds"),
    }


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


def review_filters() -> dict[str, str | int | None]:
    today = date.today()
    return {
        "operator_id": request.args.get("operator_id") or None,
        "start_date": optional_date(request.args.get("start_date"))
        or (today - timedelta(days=7)).isoformat(),
        "end_date": optional_date(request.args.get("end_date")) or today.isoformat(),
        "start_hour": bounded_int(request.args.get("start_hour"), 5, 0, 23),
        "end_hour": bounded_int(request.args.get("end_hour"), 23, 0, 23),
        "rapid_minutes": bounded_int(request.args.get("rapid_minutes"), 5, 1, 60),
        "daily_limit": bounded_int(request.args.get("daily_limit"), 8, 2, 50),
        "shift_limit": bounded_int(request.args.get("shift_limit"), 4, 2, 20),
    }


def load_review_page(kind: str) -> dict[str, Any]:
    review = CARD_REVIEWS[kind]
    filters = review_filters()
    cache_key = (kind, *filters.values())
    cached = _anomaly_cache.get(cache_key)
    if cached and monotonic() - cached[0] < CACHE_SECONDS:
        data = cached[1]
    else:
        data = query_card_alerts(filters, review["family_id"])
        _anomaly_cache[cache_key] = (monotonic(), data)
    reviews = load_review_status(kind)
    ranking = build_risk_ranking(data["alerts"], reviews)
    return {"filters": filters, "review": review, "ranking": ranking, **data}


def render_card_review(kind: str):
    try:
        payload = load_review_page(kind)
    except Exception as exc:
        logger.exception("Erro ao consultar alertas de cartoes %s", kind)
        return render_template("error.html", message=f"Não foi possível consultar os alertas: {exc}"), 500
    return render_template("card_review.html", kind=kind, **payload)


@app.get("/revisao-cartao-estudante")
def student_card_review():
    return render_card_review("estudante")


@app.get("/revisao-cartao-idoso")
def elderly_card_review():
    return render_card_review("idoso")


@app.post("/revisao/<kind>/status")
def update_review_status(kind: str):
    if kind not in CARD_REVIEWS:
        return redirect(url_for("dashboard"))
    save_review_status(kind, request.form.get("card", "").strip(), request.form.get("status", "pendente"))
    endpoint = CARD_REVIEWS[kind]["endpoint"]
    return redirect(url_for(endpoint, **{key: value for key, value in request.args.items() if value}))


@app.get("/revisao/<kind>/exportar.csv")
def export_review_csv(kind: str):
    if kind not in CARD_REVIEWS:
        return redirect(url_for("dashboard"))
    try:
        payload = load_review_page(kind)
    except Exception as exc:
        logger.exception("Erro ao exportar alertas %s", kind)
        return render_template("error.html", message=f"Não foi possível exportar os alertas: {exc}"), 500
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["tipo", "serie", "data", "operadora", "produto", "detalhe", "score", "status"])
    ranking = {item["card"]: item for item in payload["ranking"]}
    for alert_type, rows in payload["alerts"].items():
        for row in rows:
            writer.writerow(
                [
                    ALERT_LABELS.get(alert_type, alert_type),
                    row.get("card", ""),
                    row.get("event_time") or row.get("event_day") or "",
                    row.get("operator_name") or "",
                    row.get("product_name") or "",
                    row.get("gap_seconds") or row.get("validations") or row.get("shifts") or row.get("weekend_uses") or "",
                    ranking.get(row.get("card"), {}).get("score", ""),
                    ranking.get(row.get("card"), {}).get("status", "pendente"),
                ]
            )
    filename = f"alertas-{kind}-{date.today().isoformat()}.csv"
    return Response(
        output.getvalue().encode("utf-8-sig"),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.get("/operacao")
def operations():
    today = date.today()
    filters = {
        "operator_id": request.args.get("operator_id") or None,
        "start_date": optional_date(request.args.get("start_date")) or (today - timedelta(days=7)).isoformat(),
        "end_date": optional_date(request.args.get("end_date")) or today.isoformat(),
    }
    cache_key = tuple(filters.values())
    try:
        cached = _ops_cache.get(cache_key)
        if cached and monotonic() - cached[0] < CACHE_SECONDS:
            data = cached[1]
        else:
            data = query_operations(filters)
            _ops_cache[cache_key] = (monotonic(), data)
    except Exception as exc:
        logger.exception("Erro ao consultar operacao")
        return render_template("error.html", message=f"Não foi possível consultar a operação: {exc}"), 500
    return render_template("operations.html", filters=filters, **data)


@app.get("/saude-etl")
def health():
    try:
        data = query_health()
    except Exception as exc:
        logger.exception("Erro ao consultar saude do ETL")
        return render_template("error.html", message=f"Não foi possível consultar a saúde do ETL: {exc}"), 500
    return render_template("health.html", **data)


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
