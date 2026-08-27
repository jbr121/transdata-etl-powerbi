from flask import redirect, render_template, request, session, url_for

from painel.config import AUTH_ENABLED, DASHBOARD_PASSWORD, DASHBOARD_USER, SECRET_KEY
from painel.utils import safe_next_url


def configure_auth(app) -> None:
    app.secret_key = SECRET_KEY

    @app.before_request
    def require_login():
        if not AUTH_ENABLED:
            return None
        if request.endpoint in {"login", "static"}:
            return None
        if session.get("authenticated"):
            return None
        return redirect(url_for("login", next=request.full_path))


def login_route():
    error = None
    if request.method == "POST":
        user = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if user == DASHBOARD_USER and password == DASHBOARD_PASSWORD:
            session["authenticated"] = True
            next_url = safe_next_url(request.args.get("next"), url_for("dashboard"))
            return redirect(next_url)
        error = "Usuário ou senha inválidos."
    return render_template("login.html", error=error, auth_enabled=AUTH_ENABLED)


def logout_route():
    session.clear()
    return redirect(url_for("login"))
