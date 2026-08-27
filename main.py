"""
Pipeline Transdata Atlas Export -> MySQL (Power BI)
OAuth 2.0 client_credentials + paginação por âncora (startdate).

Carga:
  - Factos (paginados): incremental por janela de data (DELETE >= âncora + APPEND)
  - Cadastros: full replace (tabelas pequenas de dimensão)
"""

import json
import logging
import os
import sys
import time
from datetime import datetime
from typing import Any, Callable, Optional
from urllib.parse import urlparse

import pandas as pd
import requests
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()

# ==========================================
# CONFIGURAÇÕES E CREDENCIAIS
# ==========================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(BASE_DIR, "logs")

CLIENT_ID = os.getenv("CLIENT_ID", "").strip()
CLIENT_SECRET = os.getenv("CLIENT_SECRET", "").strip()
SYSTEM_ID = os.getenv("SYSTEM_ID", "ITJ").strip()
DB_URI = os.getenv("DB_URI", "mysql+pymysql://root:@localhost:3306/db_transdata").strip()
DATA_INICIAL = os.getenv("DATA_INICIAL", "2026-07-01T00:00:00Z").strip()

# Mapeamento Oficial das 3 Operadoras
OPERADORES = {
    "ITJ-1": "Viação Praiana Ltda",
    "ITJ-2": "CAMBORIU TRANSPORTES E TURISMO LTDA-EPP",
    "ITJ-3": "VIAÇÃO PRAIANA ITAPEMA LTDA",
}

_ops_env = os.getenv("OPERATOR_IDS", ",".join(OPERADORES.keys()))
OPERATOR_IDS = [o.strip() for o in _ops_env.split(",") if o.strip()]

OIDC_DISCOVERY = "https://atlas.itstransdata.com/auth/.well-known/openid-configuration"
TOKEN_URL_FALLBACK = "https://atlas.itstransdata.com/h/oauth2/token"
EXPORT_BASE = "https://atlas.itstransdata.com/api/export"
REQUEST_SLEEP = 0.3
MAX_PAGES = 5000
HTTP_RETRIES = 3
HTTP_RETRY_SLEEP = 2.0

logger = logging.getLogger("transdata_etl")


def configurar_logging() -> None:
    os.makedirs(LOG_DIR, exist_ok=True)
    log_file = os.path.join(LOG_DIR, f"etl_{datetime.now():%Y%m%d}.log")

    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    logger.addHandler(sh)

    logger.info("Log em ficheiro: %s", log_file)


def validar_config() -> list[str]:
    """Valida .env antes de gastar chamadas à API."""
    erros: list[str] = []
    if not CLIENT_ID or CLIENT_ID.startswith("seu_"):
        erros.append("CLIENT_ID em falta ou ainda é placeholder (.env).")
    if not CLIENT_SECRET or CLIENT_SECRET.startswith("sua_"):
        erros.append("CLIENT_SECRET em falta ou ainda é placeholder (.env).")
    if not SYSTEM_ID:
        erros.append("SYSTEM_ID vazio.")
    if not OPERATOR_IDS:
        erros.append("OPERATOR_IDS vazio.")
    if not DB_URI.startswith("mysql"):
        erros.append("DB_URI inválida (esperado mysql+pymysql://...).")
    if not DATA_INICIAL:
        erros.append("DATA_INICIAL vazia.")
    if not os.path.exists(os.path.join(BASE_DIR, ".env")):
        erros.append("Ficheiro .env não encontrado (copie de .env.example).")
    return erros


def http_request(method: str, url: str, **kwargs) -> Optional[requests.Response]:
    """GET/POST com retries para falhas de rede e HTTP 429/5xx."""
    timeout = kwargs.pop("timeout", 60)
    for tentativa in range(1, HTTP_RETRIES + 1):
        try:
            res = requests.request(method, url, timeout=timeout, **kwargs)
            if res.status_code in (429, 500, 502, 503, 504) and tentativa < HTTP_RETRIES:
                espera = HTTP_RETRY_SLEEP * tentativa
                logger.warning(
                    "HTTP %s em %s — retry %s/%s em %.1fs",
                    res.status_code,
                    url,
                    tentativa,
                    HTTP_RETRIES,
                    espera,
                )
                time.sleep(espera)
                continue
            return res
        except requests.RequestException as e:
            if tentativa >= HTTP_RETRIES:
                logger.error("Falha de rede após %s tentativas (%s): %s", HTTP_RETRIES, url, e)
                return None
            espera = HTTP_RETRY_SLEEP * tentativa
            logger.warning(
                "Erro de rede (%s) — retry %s/%s em %.1fs",
                e,
                tentativa,
                HTTP_RETRIES,
                espera,
            )
            time.sleep(espera)
    return None


# ==========================================
# AUTENTICAÇÃO OAuth 2.0
# ==========================================
def obter_token_url() -> str:
    res = http_request("GET", OIDC_DISCOVERY, timeout=15)
    if res is not None and res.status_code == 200:
        endpoint = res.json().get("token_endpoint")
        if endpoint:
            return endpoint
    logger.warning("Discovery OIDC falhou, usando fallback.")
    return TOKEN_URL_FALLBACK


def obter_token() -> Optional[str]:
    token_url = obter_token_url()
    payload = {
        "grant_type": "client_credentials",
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
    }
    headers = {"Content-Type": "application/x-www-form-urlencoded"}

    res = http_request("POST", token_url, data=payload, headers=headers, timeout=20)
    if res is None:
        logger.error("Sem resposta ao pedir token.")
        return None
    if res.status_code == 200:
        token = res.json().get("access_token")
        if token:
            logger.info("Token OAuth gerado com sucesso.")
            return token
    logger.error("Falha no token [%s]: %s", res.status_code, res.text[:300])
    return None


def auth_headers(token: str) -> dict:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "Accept-Language": "pt-BR",
    }


# ==========================================
# EXTRAÇÃO GENÉRICA
# ==========================================
def _extrair_lista(payload: Any) -> list:
    if payload is None:
        return []
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("data", "items", "results"):
            if isinstance(payload.get(key), list):
                return payload[key]
    return []


def _proxima_ancora(registros: list, campos: list[str], atual: str) -> str:
    ultimo = registros[-1]
    if not isinstance(ultimo, dict):
        return atual
    for campo in campos:
        valor = ultimo.get(campo)
        if valor:
            return valor
        if "." in campo:
            obj, sub = campo.split(".", 1)
            nested = ultimo.get(obj) or {}
            if isinstance(nested, dict) and nested.get(sub):
                return nested[sub]
    return atual


def extrair_paginado(
    token: str,
    url_builder: Callable[[str], str],
    campos_ancora: list[str],
    startdate: str,
    params: Optional[dict] = None,
) -> list:
    ancora = startdate
    todos: list = []
    visto_ancoras: set[str] = set()

    for pagina in range(1, MAX_PAGES + 1):
        if ancora in visto_ancoras:
            logger.warning("Âncora repetida — encerrando.")
            break
        visto_ancoras.add(ancora)

        url = url_builder(ancora)
        res = http_request(
            "GET",
            url,
            headers=auth_headers(token),
            params=params or {},
            timeout=60,
        )
        if res is None:
            logger.error("Erro de rede na página %s — encerrando endpoint.", pagina)
            break

        if res.status_code == 204:
            logger.info("Sem conteúdo (204).")
            break

        if res.status_code != 200:
            logger.warning("Status [%s]: %s", res.status_code, res.text[:250])
            break

        lote = _extrair_lista(res.json())
        if not lote:
            logger.info("Fim (lote vazio).")
            break

        todos.extend(lote)
        logger.info("Página %s: +%s (total %s)", pagina, len(lote), len(todos))

        nova = _proxima_ancora(lote, campos_ancora, ancora)
        if nova == ancora:
            logger.info("Âncora não avançou — fim.")
            break
        ancora = nova
        time.sleep(REQUEST_SLEEP)

    return todos


def extrair_cadastro(token: str, url: str) -> list:
    res = http_request("GET", url, headers=auth_headers(token), timeout=60)
    if res is None:
        logger.error("Erro de rede no cadastro.")
        return []

    if res.status_code == 204:
        return []
    if res.status_code != 200:
        logger.warning("Status [%s]: %s", res.status_code, res.text[:250])
        return []

    lote = _extrair_lista(res.json())
    logger.info("%s registros de cadastro", len(lote))
    return lote


def url_export(path: str, operatorid: str) -> str:
    return f"{EXPORT_BASE}{path.format(systemid=SYSTEM_ID, operatorid=operatorid)}"


def marcar_operador(registros: list, operatorid: str) -> list:
    nome = OPERADORES.get(operatorid, "")
    saida = []
    for item in registros:
        if isinstance(item, dict):
            row = dict(item)
            row["operatorid"] = operatorid
            row["operator_nome"] = nome
            saida.append(row)
        else:
            saida.append(item)
    return saida


# ==========================================
# ENDPOINTS (ativos)
# ==========================================
# data_col: coluna de data APÓS json_normalize ("." vira "_")
ENDPOINTS_PAGINADOS = [
    {
        "nome": "encerrantes",
        "tabela": "tb_encerrantes",
        "path": "/v2/system/{systemid}/operator/{operatorid}/gatherings/{date}",
        "ancora": ["date", "shift.enddate", "shift.startdate"],
        "data_cols": ["date", "shift_enddate", "shift_startdate", "data"],
    },
    {
        "nome": "turnos",
        "tabela": "tb_turnos",
        "path": "/system/{systemid}/operator/{operatorid}/shifts/{date}",
        "ancora": ["DataMov", "Data", "DataFim", "DataIni"],
        "data_cols": ["DataMov", "Data", "DataFim", "DataIni"],
    },
    {
        "nome": "acessos",
        "tabela": "tb_acessos",
        "path": "/system/{systemid}/operator/{operatorid}/shiftsaccess/{date}",
        "ancora": ["DataMov", "Data"],
        "data_cols": ["DataMov", "Data", "Data_ajustada"],
    },
    {
        "nome": "viagens",
        "tabela": "tb_viagens",
        "path": "/system/{systemid}/operator/{operatorid}/trips/{date}",
        "ancora": ["DataFim", "DataInicio"],
        "data_cols": ["DataFim", "DataInicio"],
    },
    {
        "nome": "caixas",
        "tabela": "tb_caixas",
        "path": "/v2/system/{systemid}/operator/{operatorid}/report/cashier/{date}",
        "ancora": ["closuredate"],
        "data_cols": ["closuredate"],
    },
]

ENDPOINTS_CADASTRO = [
    {
        "nome": "linhas",
        "tabela": "tb_linhas",
        "path": "/system/{systemid}/operator/{operatorid}/table/lines",
    },
    {
        "nome": "produtos",
        "tabela": "tb_produtos",
        "path": "/system/{systemid}/operator/{operatorid}/table/products",
    },
    {
        "nome": "familias",
        "tabela": "tb_familias",
        "path": "/system/{systemid}/operator/{operatorid}/table/families",
    },
    {
        "nome": "tarifas",
        "tabela": "tb_tarifas",
        "path": "/system/{systemid}/operator/{operatorid}/table/fare",
    },
    {
        "nome": "tipos_turno",
        "tabela": "tb_tipos_turno",
        "path": "/system/{systemid}/operator/{operatorid}/table/shiftstypes",
    },
    {
        "nome": "eventos",
        "tabela": "tb_eventos",
        "path": "/system/{systemid}/operator/{operatorid}/table/events",
    },
]


# ==========================================
# MYSQL — FULL (cadastros) + INCREMENTAL (factos)
# ==========================================
def _db_name_from_uri(uri: str) -> str:
    path = urlparse(uri).path or ""
    return path.lstrip("/").split("?")[0] or "db_transdata"


def _tabela_existe(engine, tabela: str) -> bool:
    db = _db_name_from_uri(DB_URI)
    sql = text(
        """
        SELECT COUNT(*) AS n
        FROM information_schema.tables
        WHERE table_schema = :db AND table_name = :tabela
        """
    )
    with engine.connect() as conn:
        n = conn.execute(sql, {"db": db, "tabela": tabela}).scalar()
    return bool(n)


def _colunas_tabela(engine, tabela: str) -> set[str]:
    db = _db_name_from_uri(DB_URI)
    sql = text(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = :db AND table_name = :tabela
        """
    )
    with engine.connect() as conn:
        rows = conn.execute(sql, {"db": db, "tabela": tabela}).fetchall()
    return {r[0] for r in rows}


def _preparar_dataframe(registros: list) -> pd.DataFrame:
    df = pd.json_normalize(registros)
    df.columns = [c.replace(".", "_") for c in df.columns]
    for col in df.columns:
        if df[col].apply(lambda x: isinstance(x, (dict, list))).any():
            df[col] = df[col].apply(
                lambda x: json.dumps(x, ensure_ascii=False)
                if isinstance(x, (dict, list))
                else x
            )
    return df


def _ancora_sql(data_inicial: str) -> str:
    """Normaliza âncora ISO para comparação textual/datetime no MySQL."""
    return (data_inicial or "").replace("Z", "").replace("T", " ")[:19]


def atualizar_resumo_diario() -> None:
    """Pré-agrega transações por operadora/dia para acelerar o painel web."""
    sql_create = text(
        """
        CREATE TABLE IF NOT EXISTS tb_resumo_diario (
            operatorid VARCHAR(32) NOT NULL,
            operator_nome VARCHAR(255),
            day DATE NOT NULL,
            transactions INT NOT NULL DEFAULT 0,
            used_value DOUBLE DEFAULT 0,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (operatorid, day),
            KEY idx_resumo_day (day)
        )
        """
    )
    sql_insert = text(
        """
        INSERT INTO tb_resumo_diario (operatorid, operator_nome, day, transactions, used_value)
        SELECT
            a.operatorid,
            MAX(a.operator_nome),
            LEFT(COALESCE(NULLIF(a.`Data`, ''), a.DataMov), 10),
            COUNT(*),
            COALESCE(SUM(a.ValorUsado), 0)
        FROM tb_acessos a
        WHERE LEFT(COALESCE(NULLIF(a.`Data`, ''), a.DataMov), 10) REGEXP '^[0-9]{4}-[0-9]{2}-[0-9]{2}'
        GROUP BY a.operatorid, LEFT(COALESCE(NULLIF(a.`Data`, ''), a.DataMov), 10)
        """
    )
    try:
        engine = create_engine(DB_URI)
        with engine.begin() as conn:
            conn.execute(sql_create)
            conn.execute(text("DELETE FROM tb_resumo_diario"))
            conn.execute(sql_insert)
        logger.info("Tabela tb_resumo_diario atualizada.")
    except Exception as e:
        logger.warning("Resumo diario nao atualizado: %s", e)


def salvar_mysql_full(registros: list, tabela: str) -> None:
    """Cadastros: substitui a tabela inteira."""
    if not registros:
        logger.warning("Nada para salvar em '%s'.", tabela)
        return

    df = _preparar_dataframe(registros)
    logger.info("[FULL] Gravando %s linhas em '%s'...", len(df), tabela)
    try:
        engine = create_engine(DB_URI)
        df.to_sql(
            name=tabela,
            con=engine,
            if_exists="replace",
            index=False,
            chunksize=1000,
            method="multi",
        )
        logger.info("Tabela '%s' recriada (full).", tabela)
    except Exception as e:
        logger.error("Erro MySQL (%s): %s", tabela, e)


def salvar_mysql_incremental(
    registros: list,
    tabela: str,
    data_cols: list[str],
    operator_ids: list[str],
    data_inicial: str,
) -> None:
    """
    Factos: apaga a janela reprocessada (data >= âncora + operadoras do run) e faz APPEND.
    Evita duplicar ao reexecutar o pipeline sem apagar histórico anterior à âncora.
    """
    if not registros:
        logger.warning("Nada para salvar em '%s'.", tabela)
        return

    df = _preparar_dataframe(registros)
    logger.info("[INCREMENTAL] Preparando %s linhas para '%s'...", len(df), tabela)

    try:
        engine = create_engine(DB_URI)

        if not _tabela_existe(engine, tabela):
            df.to_sql(
                name=tabela,
                con=engine,
                if_exists="replace",
                index=False,
                chunksize=1000,
                method="multi",
            )
            logger.info("Tabela '%s' criada pela primeira vez.", tabela)
            return

        cols_existentes = _colunas_tabela(engine, tabela)
        data_col = next((c for c in data_cols if c in cols_existentes and c in df.columns), None)
        if data_col is None:
            data_col = next((c for c in data_cols if c in df.columns), None)

        ancora = _ancora_sql(data_inicial)
        ops = [op for op in operator_ids if op]

        if data_col and "operatorid" in cols_existentes and ops:
            placeholders = ", ".join([f":op{i}" for i in range(len(ops))])
            params = {f"op{i}": op for i, op in enumerate(ops)}
            params["ancora"] = ancora
            sql = text(
                f"""
                DELETE FROM `{tabela}`
                WHERE `operatorid` IN ({placeholders})
                  AND `{data_col}` >= :ancora
                """
            )
            with engine.begin() as conn:
                result = conn.execute(sql, params)
                logger.info(
                    "Removidos %s registos (operatorid + %s >= %s).",
                    result.rowcount,
                    data_col,
                    ancora,
                )
        elif data_col and data_col in cols_existentes:
            sql = text(f"DELETE FROM `{tabela}` WHERE `{data_col}` >= :ancora")
            with engine.begin() as conn:
                result = conn.execute(sql, {"ancora": ancora})
                logger.info("Removidos %s registos (%s >= %s).", result.rowcount, data_col, ancora)
        else:
            logger.warning(
                "Sem coluna de data compatível para DELETE seletivo — "
                "append simples (pode haver duplicados)."
            )

        cols_comuns = [c for c in df.columns if c in cols_existentes]
        if not cols_comuns:
            logger.error("Nenhuma coluna em comum com '%s'. Abortado.", tabela)
            return
        if len(cols_comuns) < len(df.columns):
            logger.info(
                "Append com %s/%s colunas (schema estável).",
                len(cols_comuns),
                len(df.columns),
            )
        df_out = df[cols_comuns]

        df_out.to_sql(
            name=tabela,
            con=engine,
            if_exists="append",
            index=False,
            chunksize=1000,
            method="multi",
        )
        logger.info("Append de %s linhas em '%s'.", len(df_out), tabela)
    except Exception as e:
        logger.error("Erro MySQL incremental (%s): %s", tabela, e)


# ==========================================
# EXECUÇÃO PRINCIPAL
# ==========================================
def main() -> None:
    configurar_logging()

    erros = validar_config()
    if erros:
        for erro in erros:
            logger.error("Config: %s", erro)
        logger.error("Abortado. Corrija o .env (veja .env.example) e volte a correr.")
        sys.exit(1)

    logger.info("=" * 60)
    logger.info("TRANSDATA EXPORT -> MYSQL")
    logger.info("Sistema     : %s", SYSTEM_ID)
    logger.info("Operadores  : %s", ", ".join(OPERATOR_IDS))
    logger.info("Âncora      : %s", DATA_INICIAL)
    logger.info("Factos      : carga INCREMENTAL (janela de data)")
    logger.info("Cadastros   : carga FULL (replace)")
    logger.info("HTTP retries: %s", HTTP_RETRIES)
    logger.info("=" * 60)

    token = obter_token()
    if not token:
        logger.error("Abortado: sem token.")
        sys.exit(1)

    for ep in ENDPOINTS_PAGINADOS:
        logger.info("▶ %s", ep["nome"].upper())
        todos: list = []
        for op in OPERATOR_IDS:
            logger.info("  · %s (%s)", op, OPERADORES.get(op, ""))
            path_tpl = ep["path"]

            def build_url(date: str, _op=op, _path=path_tpl) -> str:
                return url_export(_path.replace("{date}", date), _op)

            dados = extrair_paginado(token, build_url, ep["ancora"], DATA_INICIAL)
            if not dados and ep["nome"] == "acessos":
                logger.warning(
                    "  · %s: 0 acessos — tentando ancora alternativa (campo Data).",
                    op,
                )
                dados = extrair_paginado(token, build_url, ["Data", "DataMov"], DATA_INICIAL)
            logger.info("  · %s (%s): %s registros", op, OPERADORES.get(op, ""), len(dados))
            if len(dados) == 0:
                logger.warning(
                    "  · ATENCAO %s sem dados em '%s'. Verifique operadora na API Atlas.",
                    op,
                    ep["nome"],
                )
            todos.extend(marcar_operador(dados, op))

        salvar_mysql_incremental(
            todos,
            ep["tabela"],
            data_cols=ep.get("data_cols", []),
            operator_ids=OPERATOR_IDS,
            data_inicial=DATA_INICIAL,
        )
        if ep["nome"] == "acessos":
            atualizar_resumo_diario()

    for ep in ENDPOINTS_CADASTRO:
        logger.info("▶ CADASTRO: %s", ep["nome"].upper())
        todos = []
        for op in OPERATOR_IDS:
            logger.info("  · %s (%s)", op, OPERADORES.get(op, ""))
            dados = extrair_cadastro(token, url_export(ep["path"], op))
            todos.extend(marcar_operador(dados, op))
        salvar_mysql_full(todos, ep["tabela"])

    logger.info("Pipeline finalizado com sucesso.")


if __name__ == "__main__":
    main()
