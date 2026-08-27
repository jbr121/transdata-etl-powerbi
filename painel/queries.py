import os
from datetime import date, datetime
from typing import Any

from sqlalchemy import text

from painel.config import ALERT_LABELS, OPERADORES, RISK_WEIGHTS
from painel.db import db_engine
from painel.reviews import build_risk_ranking, record_alert_totals
from painel.utils import event_ts_sql, filter_sql, format_card


def configured_operators() -> list[dict[str, str]]:
    return [
        {"operatorid": operator_id, "operator_nome": OPERADORES.get(operator_id, operator_id)}
        for operator_id in OPERADORES
    ]


def _summary_table_available(conn) -> bool:
    """Checks information_schema so a missing table does not abort the transaction."""
    row = conn.execute(
        text(
            """
            SELECT COUNT(*)
            FROM information_schema.tables
            WHERE table_schema = DATABASE() AND table_name = 'tb_resumo_diario'
            """
        )
    ).scalar()
    return bool(row)


def query_dashboard(filters: dict[str, str | None]) -> dict[str, Any]:
    """Returns aggregated, non-personal data for the internal dashboard."""
    trips_available = not (filters["family_id"] or filters["product_id"])
    access_filter, access_params = filter_sql(
        "a",
        "a.`Data`",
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

    use_summary = not (filters["family_id"] or filters["product_id"])

    with db_engine().connect() as conn:
        operators = configured_operators()

        families = conn.execute(
            text(
                """
                SELECT FamiliaID AS id, MAX(Descricao) AS name
                FROM tb_familias
                WHERE FamiliaID IS NOT NULL
                GROUP BY FamiliaID
                ORDER BY name
                """
            )
        ).mappings().all()

        products = conn.execute(
            text(
                """
                SELECT ProdutoID AS id, MAX(Descricao) AS name
                FROM tb_produtos
                WHERE ProdutoID IS NOT NULL
                GROUP BY ProdutoID
                ORDER BY name
                """
            )
        ).mappings().all()

        summary_ok = use_summary and _summary_table_available(conn)
        if summary_ok:
            summary_filter = ""
            summary_params: dict[str, str] = {}
            if filters["operator_id"]:
                summary_filter += " AND r.operatorid = :operator_id"
                summary_params["operator_id"] = filters["operator_id"]
            if filters["start_date"]:
                summary_filter += " AND r.day >= :start_date"
                summary_params["start_date"] = filters["start_date"]
            if filters["end_date"]:
                summary_filter += " AND r.day <= :end_date"
                summary_params["end_date"] = filters["end_date"]

            metrics = conn.execute(
                text(
                    f"""
                    SELECT
                        COALESCE(SUM(r.transactions), 0) AS transactions,
                        COALESCE(SUM(r.used_value), 0) AS used_value,
                        COUNT(DISTINCT r.operatorid) AS active_operators
                    FROM tb_resumo_diario r
                    WHERE 1=1 {summary_filter}
                    """
                ),
                summary_params,
            ).mappings().one()

            daily = conn.execute(
                text(
                    f"""
                    SELECT r.day, SUM(r.transactions) AS total, SUM(r.used_value) AS used_value
                    FROM tb_resumo_diario r
                    WHERE 1=1 {summary_filter}
                    GROUP BY r.day
                    ORDER BY r.day
                    """
                ),
                summary_params,
            ).mappings().all()

            access_by_operator = conn.execute(
                text(
                    f"""
                    SELECT
                        r.operatorid,
                        MAX(r.operator_nome) AS name,
                        SUM(r.transactions) AS transactions,
                        SUM(r.used_value) AS used_value
                    FROM tb_resumo_diario r
                    WHERE 1=1 {summary_filter}
                    GROUP BY r.operatorid
                    ORDER BY transactions DESC
                    """
                ),
                summary_params,
            ).mappings().all()

            by_operator = conn.execute(
                text(
                    f"""
                    SELECT MAX(r.operator_nome) AS name, SUM(r.transactions) AS total
                    FROM tb_resumo_diario r
                    WHERE 1=1 {summary_filter}
                    GROUP BY r.operatorid
                    ORDER BY total DESC
                    """
                ),
                summary_params,
            ).mappings().all()
        else:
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

            daily = conn.execute(
                text(
                    f"""
                    SELECT
                        DATE(a.`Data`) AS day,
                        COUNT(*) AS total,
                        COALESCE(SUM(a.ValorUsado), 0) AS used_value
                    FROM tb_acessos a
                    WHERE 1=1 {access_filter}
                    GROUP BY DATE(a.`Data`)
                    ORDER BY day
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

        trips = None
        trips_by_operator = []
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

        if summary_ok:
            top_products = []
            card_types = []
        else:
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
        "used_summary_table": summary_ok,
    }


def query_card_alerts(filters: dict[str, str | int | None], family_id: int, kind: str = "") -> dict[str, Any]:
    """Returns operational alerts for a card family (e.g. Escolar, Gratuitos)."""
    where = [
        "p.FamiliaID = :family_id",
        "a.NumSerie IS NOT NULL",
        "a.NumSerie <> 0",
        "NULLIF(a.`Data`, '') IS NOT NULL",
    ]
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
    event_ts = event_ts_sql("a")
    if filters["start_date"]:
        where.append(f"{event_ts} >= :start_date")
        params["start_date"] = str(filters["start_date"])
    if filters["end_date"]:
        where.append(f"{event_ts} < DATE_ADD(:end_date, INTERVAL 1 DAY)")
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
        operators = configured_operators()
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

    if kind:
        record_alert_totals(kind, str(filters.get("end_date") or date.today()), totals)

    return {"operators": operators, "alerts": alert_rows, "totals": totals}


def query_operations(filters: dict[str, str | None]) -> dict[str, Any]:
    """Returns operational analytics: heatmap, hourly revenue, drops and lines."""
    access_filter, access_params = filter_sql(
        "a", "a.`Data`", filters["operator_id"], filters["start_date"], filters["end_date"]
    )
    ts = event_ts_sql("a")
    with db_engine().connect() as conn:
        operators = configured_operators()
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
    from painel.config import LOG_DIR

    today_log = os.path.join(LOG_DIR, f"etl_{date.today():%Y%m%d}.log")
    freshness = []
    now = datetime.utcnow()
    with db_engine().connect() as conn:
        summary_ok = _summary_table_available(conn)
        for operator_id, operator_name in OPERADORES.items():
            if summary_ok:
                row = conn.execute(
                    text(
                        """
                        SELECT MAX(day) AS last_event, COALESCE(SUM(transactions), 0) AS transactions
                        FROM tb_resumo_diario
                        WHERE operatorid = :op
                        """
                    ),
                    {"op": operator_id},
                ).mappings().one()
                last_event = str(row["last_event"] or "")
                transactions = int(row["transactions"] or 0)
            else:
                last_event = conn.execute(
                    text(
                        """
                        SELECT a.`Data`
                        FROM tb_acessos a
                        WHERE a.operatorid = :op AND NULLIF(a.`Data`, '') IS NOT NULL
                        ORDER BY a.`Data` DESC
                        LIMIT 1
                        """
                    ),
                    {"op": operator_id},
                ).scalar()
                last_event = str(last_event or "")
                transactions = 0
            stale = True
            parsed = None
            try:
                parsed = datetime.fromisoformat(last_event.replace("Z", "+00:00")).replace(tzinfo=None)
                stale = (now - parsed).days >= 2
            except ValueError:
                parsed = None
            freshness.append(
                {
                    "operatorid": operator_id,
                    "operator_name": operator_name,
                    "last_event": last_event,
                    "transactions": transactions,
                    "stale": stale,
                    "parsed": parsed,
                }
            )
    return {
        "operators": freshness,
        "etl_log_exists": os.path.isfile(today_log),
        "etl_log_name": os.path.basename(today_log),
        "checked_at": datetime.now().isoformat(timespec="seconds"),
    }


def build_review_ranking(alerts: dict[str, list], reviews: dict[str, str]) -> list[dict[str, Any]]:
    return build_risk_ranking(alerts, reviews, RISK_WEIGHTS, ALERT_LABELS)
