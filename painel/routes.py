import csv
import io
from datetime import date, timedelta
from time import monotonic

from flask import Response, redirect, render_template, request, url_for

from painel.auth import configure_auth, login_route, logout_route
from painel.config import ALERT_LABELS, CACHE_SECONDS, CARD_REVIEWS
from painel.db import ensure_read_indexes
from painel.pdf_export import build_review_pdf
from painel.queries import (
    build_review_ranking,
    query_card_alerts,
    query_dashboard,
    query_health,
    query_operations,
)
from painel.reviews import load_alert_history, load_review_status, save_review_status
from painel.utils import bounded_int, optional_date


def register_routes(app, logger) -> None:
    configure_auth(app)
    _dashboard_cache: dict[tuple[str | None, ...], tuple[float, dict]] = {}
    _anomaly_cache: dict[tuple[str | int | None, ...], tuple[float, dict]] = {}
    _ops_cache: dict[tuple[str | None, ...], tuple[float, dict]] = {}

    @app.route("/login", methods=["GET", "POST"])
    def login():
        return login_route()

    @app.get("/logout")
    def logout():
        return logout_route()

    @app.get("/")
    def dashboard():
        today = date.today()
        filters = {
            "operator_id": request.args.get("operator_id") or None,
            "start_date": optional_date(request.args.get("start_date"))
            or (today - timedelta(days=7)).isoformat(),
            "end_date": optional_date(request.args.get("end_date")) or today.isoformat(),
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

    def review_filters():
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

    def load_review_page(kind: str):
        review = CARD_REVIEWS[kind]
        filters = review_filters()
        cache_key = (kind, *filters.values())
        cached = _anomaly_cache.get(cache_key)
        if cached and monotonic() - cached[0] < CACHE_SECONDS:
            data = cached[1]
        else:
            data = query_card_alerts(filters, review["family_id"], kind=kind)
            _anomaly_cache[cache_key] = (monotonic(), data)
        reviews = load_review_status(kind)
        ranking = build_review_ranking(data["alerts"], reviews)
        history = load_alert_history(kind)
        return {"filters": filters, "review": review, "ranking": ranking, "alert_history": history, **data}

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

    @app.get("/revisao/<kind>/exportar.pdf")
    def export_review_pdf(kind: str):
        if kind not in CARD_REVIEWS:
            return redirect(url_for("dashboard"))
        try:
            payload = load_review_page(kind)
        except Exception as exc:
            logger.exception("Erro ao exportar PDF %s", kind)
            return render_template("error.html", message=f"Não foi possível exportar o PDF: {exc}"), 500
        pdf_bytes = build_review_pdf(kind, payload)
        filename = f"alertas-{kind}-{date.today().isoformat()}.pdf"
        return Response(
            pdf_bytes,
            mimetype="application/pdf",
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

    app.ensure_read_indexes = ensure_read_indexes
