import os

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(BASE_DIR, "logs")
DATA_DIR = os.path.join(BASE_DIR, "data")
REVIEW_DB = os.path.join(DATA_DIR, "reviews.sqlite")

load_dotenv(os.path.join(BASE_DIR, ".env"))

DB_URI = os.getenv("DB_URI", "").strip()
HOST = os.getenv("DASHBOARD_HOST", "0.0.0.0").strip()
PORT = int(os.getenv("DASHBOARD_PORT", "5050"))
CACHE_SECONDS = 60
SECRET_KEY = os.getenv("DASHBOARD_SECRET_KEY", "transdata-local-dev-change-me").strip()
DASHBOARD_USER = os.getenv("DASHBOARD_USER", "").strip()
DASHBOARD_PASSWORD = os.getenv("DASHBOARD_PASSWORD", "").strip()
AUTH_ENABLED = bool(DASHBOARD_USER and DASHBOARD_PASSWORD)
ALERT_EMAIL_THRESHOLD = int(os.getenv("ALERT_EMAIL_THRESHOLD", "10"))

OPERADORES = {
    "ITJ-1": "Viação Praiana Ltda",
    "ITJ-2": "CAMBORIU TRANSPORTES E TURISMO LTDA-EPP",
    "ITJ-3": "VIAÇÃO PRAIANA ITAPEMA LTDA",
}
_ops_env = os.getenv("OPERATOR_IDS", ",".join(OPERADORES.keys()))
OPERATOR_IDS = [item.strip() for item in _ops_env.split(",") if item.strip()]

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
    ("tb_acessos", "idx_access_operator_date", "operatorid(20), `Data`(19)"),
    ("tb_acessos", "idx_access_operator_product", "operatorid(20), ProdutoID"),
    ("tb_viagens", "idx_trip_operator_date", "operatorid(20), DataInicio(19)"),
    ("tb_produtos", "idx_product_operator_product", "operatorid(20), ProdutoID"),
    ("tb_familias", "idx_family_operator_family", "operatorid(20), FamiliaID"),
)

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
