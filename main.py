"""
Pipeline Transdata Atlas Export -> MySQL (Power BI)
OAuth 2.0 client_credentials + paginação por âncora (startdate).
"""

import json
import os
import time
from typing import Any, Callable, Optional

import pandas as pd
import requests
from dotenv import load_dotenv
from sqlalchemy import create_engine

load_dotenv()

# ==========================================
# CONFIGURAÇÕES E CREDENCIAIS
# ==========================================
CLIENT_ID = os.getenv("CLIENT_ID", "")
CLIENT_SECRET = os.getenv("CLIENT_SECRET", "")
SYSTEM_ID = os.getenv("SYSTEM_ID", "ITJ")
DB_URI = os.getenv("DB_URI", "mysql+pymysql://root:@localhost:3306/db_transdata")
DATA_INICIAL = os.getenv("DATA_INICIAL", "2026-07-01T00:00:00Z")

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


# ==========================================
# AUTENTICAÇÃO OAuth 2.0
# ==========================================
def obter_token_url() -> str:
    try:
        res = requests.get(OIDC_DISCOVERY, timeout=15)
        if res.status_code == 200:
            endpoint = res.json().get("token_endpoint")
            if endpoint:
                return endpoint
    except Exception as e:
        print(f"⚠️ Discovery OIDC falhou ({e}), usando fallback.")
    return TOKEN_URL_FALLBACK


def obter_token() -> Optional[str]:
    if not CLIENT_ID or not CLIENT_SECRET:
        print("❌ Defina CLIENT_ID e CLIENT_SECRET no ficheiro .env (veja .env.example).")
        return None

    token_url = obter_token_url()
    payload = {
        "grant_type": "client_credentials",
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
    }
    headers = {"Content-Type": "application/x-www-form-urlencoded"}

    try:
        res = requests.post(token_url, data=payload, headers=headers, timeout=20)
        if res.status_code == 200:
            token = res.json().get("access_token")
            if token:
                print("🔑 Token OAuth gerado com sucesso.")
                return token
        print(f"❌ Falha no token [{res.status_code}]: {res.text[:300]}")
    except Exception as e:
        print(f"❌ Erro ao obter token: {e}")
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
            print("    ⚠️ Âncora repetida — encerrando.")
            break
        visto_ancoras.add(ancora)

        url = url_builder(ancora)
        try:
            res = requests.get(
                url,
                headers=auth_headers(token),
                params=params or {},
                timeout=60,
            )
        except Exception as e:
            print(f"    ❌ Erro de rede: {e}")
            break

        if res.status_code == 204:
            print("    🏁 Sem conteúdo (204).")
            break

        if res.status_code != 200:
            print(f"    ⚠️ Status [{res.status_code}]: {res.text[:250]}")
            break

        lote = _extrair_lista(res.json())
        if not lote:
            print("    🏁 Fim (lote vazio).")
            break

        todos.extend(lote)
        print(f"    📦 Página {pagina}: +{len(lote)} (total {len(todos)})")

        nova = _proxima_ancora(lote, campos_ancora, ancora)
        if nova == ancora:
            print("    🏁 Âncora não avançou — fim.")
            break
        ancora = nova
        time.sleep(REQUEST_SLEEP)

    return todos


def extrair_cadastro(token: str, url: str) -> list:
    try:
        res = requests.get(url, headers=auth_headers(token), timeout=60)
    except Exception as e:
        print(f"    ❌ Erro de rede: {e}")
        return []

    if res.status_code == 204:
        return []
    if res.status_code != 200:
        print(f"    ⚠️ Status [{res.status_code}]: {res.text[:250]}")
        return []

    lote = _extrair_lista(res.json())
    print(f"    📦 {len(lote)} registros")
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
ENDPOINTS_PAGINADOS = [
    {
        "nome": "encerrantes",
        "tabela": "tb_encerrantes",
        "path": "/v2/system/{systemid}/operator/{operatorid}/gatherings/{date}",
        "ancora": ["date", "shift.enddate", "shift.startdate"],
    },
    {
        "nome": "turnos",
        "tabela": "tb_turnos",
        "path": "/system/{systemid}/operator/{operatorid}/shifts/{date}",
        "ancora": ["DataMov", "Data", "DataFim", "DataIni"],
    },
    {
        "nome": "acessos",
        "tabela": "tb_acessos",
        "path": "/system/{systemid}/operator/{operatorid}/shiftsaccess/{date}",
        "ancora": ["DataMov", "Data"],
    },
    {
        "nome": "viagens",
        "tabela": "tb_viagens",
        "path": "/system/{systemid}/operator/{operatorid}/trips/{date}",
        "ancora": ["DataFim", "DataInicio"],
    },
    {
        "nome": "caixas",
        "tabela": "tb_caixas",
        "path": "/v2/system/{systemid}/operator/{operatorid}/report/cashier/{date}",
        "ancora": ["closuredate"],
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
# MYSQL (Tratamento para dicionários/listas)
# ==========================================
def salvar_mysql(registros: list, tabela: str) -> None:
    if not registros:
        print(f"  ⚠️ Nada para salvar em '{tabela}'.")
        return

    df = pd.json_normalize(registros)
    df.columns = [c.replace(".", "_") for c in df.columns]

    # Converte dicionários e listas internas para texto JSON (evita erro no MySQL)
    for col in df.columns:
        if df[col].apply(lambda x: isinstance(x, (dict, list))).any():
            df[col] = df[col].apply(
                lambda x: json.dumps(x, ensure_ascii=False)
                if isinstance(x, (dict, list))
                else x
            )

    print(f"  💾 Gravando {len(df)} linhas em '{tabela}'...")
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
        print(f"  ✅ Tabela '{tabela}' atualizada.")
    except Exception as e:
        print(f"  ❌ Erro MySQL ({tabela}): {e}")


# ==========================================
# EXECUÇÃO PRINCIPAL
# ==========================================
def main() -> None:
    print("=" * 60)
    print("🚀 TRANSDATA EXPORT -> MYSQL")
    print(f"   Sistema    : {SYSTEM_ID}")
    print(f"   Operadores: {', '.join(OPERATOR_IDS)}")
    print(f"   Âncora     : {DATA_INICIAL}")
    print("=" * 60)

    token = obter_token()
    if not token:
        print("❌ Abortado: sem token.")
        return

    for ep in ENDPOINTS_PAGINADOS:
        print(f"\n▶ {ep['nome'].upper()}")
        todos: list = []
        for op in OPERATOR_IDS:
            print(f"  · {op} ({OPERADORES.get(op, '')})")
            path_tpl = ep["path"]

            def build_url(date: str, _op=op, _path=path_tpl) -> str:
                return url_export(_path.replace("{date}", date), _op)

            dados = extrair_paginado(token, build_url, ep["ancora"], DATA_INICIAL)
            todos.extend(marcar_operador(dados, op))
        salvar_mysql(todos, ep["tabela"])

    for ep in ENDPOINTS_CADASTRO:
        print(f"\n▶ CADASTRO: {ep['nome'].upper()}")
        todos = []
        for op in OPERATOR_IDS:
            print(f"  · {op} ({OPERADORES.get(op, '')})")
            dados = extrair_cadastro(token, url_export(ep["path"], op))
            todos.extend(marcar_operador(dados, op))
        salvar_mysql(todos, ep["tabela"])

    print("\n🎉 Pipeline finalizado.")


if __name__ == "__main__":
    main()