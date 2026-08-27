"""Gera um resumo diario operacional e, se configurado, envia por e-mail."""

from __future__ import annotations

import os
import smtplib
import sys
from datetime import date, timedelta
from email.message import EmailMessage

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from dashboard import LOG_DIR, configure_logging, logger, query_card_alerts, query_dashboard, query_health  # noqa: E402
from painel.config import ALERT_EMAIL_THRESHOLD  # noqa: E402
from painel.reviews import build_risk_ranking  # noqa: E402
from painel.config import ALERT_LABELS, RISK_WEIGHTS  # noqa: E402


def build_summary() -> str:
    today = date.today()
    start = (today - timedelta(days=1)).isoformat()
    end = today.isoformat()
    filters = {
        "operator_id": None,
        "start_date": start,
        "end_date": end,
        "family_id": None,
        "product_id": None,
    }
    alert_filters = {
        "operator_id": None,
        "start_date": start,
        "end_date": end,
        "start_hour": 5,
        "end_hour": 23,
        "rapid_minutes": 5,
        "daily_limit": 8,
        "shift_limit": 4,
    }
    dashboard = query_dashboard(filters)
    health = query_health()
    student = query_card_alerts(alert_filters, 3)
    elderly = query_card_alerts(alert_filters, 5)
    student_rank = build_risk_ranking(student["alerts"], {}, RISK_WEIGHTS, ALERT_LABELS)
    elderly_rank = build_risk_ranking(elderly["alerts"], {}, RISK_WEIGHTS, ALERT_LABELS)
    high_student = [item for item in student_rank if item["score"] >= ALERT_EMAIL_THRESHOLD]
    high_elderly = [item for item in elderly_rank if item["score"] >= ALERT_EMAIL_THRESHOLD]

    metrics = dashboard["metrics"]
    stale = [item["operator_name"] or item["operatorid"] for item in health["operators"] if item["stale"]]
    lines = [
        f"Resumo operacional Transdata {today.isoformat()}",
        "",
        f"Transacoes (24h): {metrics['transactions']}",
        f"Valor usado (24h): {metrics['used_value']}",
        f"Viagens (24h): {metrics.get('trips')}",
        f"Log ETL de hoje: {'sim' if health['etl_log_exists'] else 'nao'}",
        f"Operadoras atrasadas: {', '.join(stale) if stale else 'nenhuma'}",
        "",
        "Alertas estudante:",
        f"  fora do horario={student['totals']['out_of_hours']} repeticao={student['totals']['rapid_repeat']} volume={student['totals']['high_volume']}",
        f"  series score>={ALERT_EMAIL_THRESHOLD}: {len(high_student)}",
        "Alertas idoso/gratuito:",
        f"  fora do horario={elderly['totals']['out_of_hours']} repeticao={elderly['totals']['rapid_repeat']} volume={elderly['totals']['high_volume']}",
        f"  series score>={ALERT_EMAIL_THRESHOLD}: {len(high_elderly)}",
        "",
        "Painel: http://localhost:5050",
    ]
    if high_student or high_elderly:
        lines.append("")
        lines.append("ATENCAO — series com score elevado:")
        for item in high_student[:10]:
            lines.append(f"  [estudante] {item['card']} score={item['score']} ({item['flags']})")
        for item in high_elderly[:10]:
            lines.append(f"  [idoso] {item['card']} score={item['score']} ({item['flags']})")
    return "\n".join(lines)


def send_email(body: str) -> None:
    host = os.getenv("SMTP_HOST", "").strip()
    recipient = os.getenv("SUMMARY_EMAIL", "").strip()
    if not host or not recipient:
        return
    message = EmailMessage()
    message["Subject"] = f"Resumo Transdata {date.today().isoformat()}"
    message["From"] = os.getenv("SMTP_FROM", recipient)
    message["To"] = recipient
    message.set_content(body)
    port = int(os.getenv("SMTP_PORT", "587"))
    user = os.getenv("SMTP_USER", "").strip()
    password = os.getenv("SMTP_PASSWORD", "").strip()
    with smtplib.SMTP(host, port, timeout=20) as smtp:
        smtp.starttls()
        if user:
            smtp.login(user, password)
        smtp.send_message(message)


def main() -> None:
    configure_logging()
    os.makedirs(LOG_DIR, exist_ok=True)
    body = build_summary()
    path = os.path.join(LOG_DIR, f"resumo_{date.today():%Y%m%d}.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(body)
    logger.info("Resumo diario gravado em %s", path)
    print(body)
    try:
        send_email(body)
    except Exception:
        logger.exception("Falha ao enviar e-mail do resumo diario")


if __name__ == "__main__":
    main()
