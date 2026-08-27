"""Testes de rotas Flask (sem MySQL)."""

from painel.app import app


def test_login_page_renders():
    app.config["TESTING"] = True
    with app.test_client() as client:
        response = client.get("/login")
        assert response.status_code == 200
        assert b"Entrar no painel" in response.data
