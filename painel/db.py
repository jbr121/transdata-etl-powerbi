import logging

from sqlalchemy import create_engine, text

from painel.config import DB_URI, READ_INDEXES

logger = logging.getLogger("transdata_dashboard")
_engine = None


def db_engine():
    global _engine
    if not DB_URI.startswith("mysql"):
        raise RuntimeError("DB_URI ausente ou inválida no .env.")
    if _engine is None:
        _engine = create_engine(DB_URI, pool_pre_ping=True)
    return _engine


def ensure_read_indexes() -> None:
    """Creates non-unique indexes once, each in its own transaction."""
    engine = db_engine()
    for table, index_name, columns in READ_INDEXES:
        try:
            with engine.begin() as conn:
                indexes = conn.execute(text(f"SHOW INDEX FROM `{table}`")).mappings().all()
                if any(index_data["Key_name"] == index_name for index_data in indexes):
                    continue
                conn.execute(text(f"CREATE INDEX `{index_name}` ON `{table}` ({columns})"))
                logger.info("Indice de leitura criado: %s.%s", table, index_name)
        except Exception:
            logger.warning(
                "Indice %s.%s não criado agora porque o MySQL está ocupado.",
                table,
                index_name,
            )
