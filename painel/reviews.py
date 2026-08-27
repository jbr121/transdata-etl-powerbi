import os
import sqlite3
from datetime import datetime
from typing import Any

from painel.config import DATA_DIR, REVIEW_DB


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
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS alert_daily_stats (
            kind TEXT NOT NULL,
            day TEXT NOT NULL,
            alert_type TEXT NOT NULL,
            total INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (kind, day, alert_type)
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


def record_alert_totals(kind: str, day: str, totals: dict[str, int]) -> None:
    with review_connection() as conn:
        for alert_type, total in totals.items():
            conn.execute(
                """
                INSERT INTO alert_daily_stats (kind, day, alert_type, total)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(kind, day, alert_type) DO UPDATE SET total = excluded.total
                """,
                (kind, day, alert_type, int(total)),
            )
        conn.commit()


def load_alert_history(kind: str, days: int = 30) -> list[dict[str, Any]]:
    with review_connection() as conn:
        rows = conn.execute(
            """
            SELECT day, alert_type, total
            FROM alert_daily_stats
            WHERE kind = ?
            ORDER BY day DESC, alert_type
            LIMIT ?
            """,
            (kind, days * 10),
        ).fetchall()
    by_day: dict[str, dict[str, Any]] = {}
    for day, alert_type, total in rows:
        item = by_day.setdefault(day, {"day": day, "total": 0, "by_type": {}})
        item["by_type"][alert_type] = total
        item["total"] += total
    return sorted(by_day.values(), key=lambda item: item["day"])


def build_risk_ranking(
    alerts: dict[str, list[dict[str, Any]]],
    reviews: dict[str, str],
    risk_weights: dict[str, int],
    alert_labels: dict[str, str],
) -> list[dict[str, Any]]:
    scores: dict[str, dict[str, Any]] = {}
    for alert_type, rows in alerts.items():
        weight = risk_weights.get(alert_type, 1)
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
            item["flags"].add(alert_labels.get(alert_type, alert_type))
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
