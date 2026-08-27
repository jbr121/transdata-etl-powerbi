import logging
import os
import sys
from logging.handlers import RotatingFileHandler

from flask import Flask
from waitress import serve

from painel.config import DB_URI, HOST, LOG_DIR, PORT
from painel.routes import register_routes

logger = logging.getLogger("transdata_dashboard")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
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


register_routes(app, logger)


def main() -> None:
    configure_logging()
    if not DB_URI.startswith("mysql"):
        logger.error("DB_URI ausente ou inválida no .env.")
        print("ERRO: Defina DB_URI no .env.")
        sys.exit(1)
    app.ensure_read_indexes()
    logger.info("Painel iniciado em http://%s:%s", HOST, PORT)
    serve(app, host=HOST, port=PORT, threads=4)


if __name__ == "__main__":
    main()
