"""
Ponto de entrada do painel web interno.

Mantido para compatibilidade com scripts existentes (run_dashboard.bat, daily_summary.py).
"""

from painel.app import app, configure_logging, logger, main
from painel.config import CACHE_SECONDS, LOG_DIR
from painel.queries import query_card_alerts, query_dashboard, query_health, query_operations

__all__ = [
    "app",
    "CACHE_SECONDS",
    "LOG_DIR",
    "configure_logging",
    "logger",
    "main",
    "query_card_alerts",
    "query_dashboard",
    "query_health",
    "query_operations",
]

if __name__ == "__main__":
    main()
