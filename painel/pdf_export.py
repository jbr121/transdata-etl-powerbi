"""Gera PDF simples do ranking de alertas com fpdf2."""

from __future__ import annotations

from datetime import date
from io import BytesIO
from typing import Any

from fpdf import FPDF

from painel.config import ALERT_LABELS, CARD_REVIEWS


class ReviewPDF(FPDF):
    def header(self):
        self.set_font("Helvetica", "B", 14)
        self.cell(0, 10, "Painel Transdata - Revisao de alertas")
        self.ln()
        self.ln(2)


def build_review_pdf(kind: str, payload: dict[str, Any]) -> bytes:
    review = CARD_REVIEWS[kind]
    pdf = ReviewPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "", 11)
    pdf.multi_cell(
        0,
        6,
        f"{review['title']}\nPeriodo: {payload['filters']['start_date']} a {payload['filters']['end_date']}",
    )
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Totais por tipo de alerta")
    pdf.ln()
    pdf.set_font("Helvetica", "", 10)
    for alert_type, total in payload["totals"].items():
        label = ALERT_LABELS.get(alert_type, alert_type)
        pdf.cell(0, 6, f"  - {label}: {total}")
        pdf.ln()
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Ranking de risco (top 50)")
    pdf.ln()
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(35, 7, "Serie", border=1)
    pdf.cell(15, 7, "Score", border=1)
    pdf.cell(18, 7, "Nivel", border=1)
    pdf.cell(0, 7, "Alertas", border=1)
    pdf.ln()
    pdf.set_font("Helvetica", "", 9)
    for item in payload["ranking"]:
        pdf.cell(35, 6, str(item["card"])[:18], border=1)
        pdf.cell(15, 6, str(item["score"]), border=1)
        pdf.cell(18, 6, str(item["level"]), border=1)
        pdf.cell(0, 6, str(item["flags"])[:80], border=1)
        pdf.ln()

    pdf.ln(6)
    pdf.set_font("Helvetica", "I", 8)
    pdf.cell(0, 5, f"Gerado em {date.today().isoformat()} - uso interno")
    pdf.ln()

    buffer = BytesIO()
    pdf.output(buffer)
    return buffer.getvalue()
