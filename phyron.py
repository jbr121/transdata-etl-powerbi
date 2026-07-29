"""
Protótipo antigo de ETL (legado).
Preferir main.py — este ficheiro existe só como referência de evolução do projeto.
"""

import os
import time

import mysql.connector
import requests
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("TRANSDATA_TOKEN", "")
OPERACAO = os.getenv("SYSTEM_NAME", "ITAJAI-ITAJAI")
BASE_URL = f"https://atlas.itstransdata.com/api/v1/system/{OPERACAO}"

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "db_transdata"),
    "port": int(os.getenv("DB_PORT", "3306")),
}


def salvar_encerrantes_mysql(registros):
    if not registros:
        print("⚠️ Nenhum registro retornado para salvar.")
        return

    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()

        query = """
            INSERT INTO tb_turnos (TurnoID, LineID, LineName, ValorArrecadado, DataHora)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                LineID = VALUES(LineID),
                LineName = VALUES(LineName),
                ValorArrecadado = VALUES(ValorArrecado),
                DataHora = VALUES(DataHora);
        """

        dados_preparados = [
            (
                r.get("id") or r.get("turnoId"),
                r.get("lineid") or r.get("lineId"),
                r.get("linename") or r.get("lineName"),
                r.get("valorArrecadado", 0.0),
                r.get("dataHora") or r.get("data"),
            )
            for r in registros
        ]

        cursor.executemany(query, dados_preparados)
        conn.commit()
        print(f"✅ {cursor.rowcount} registros inseridos/atualizados no MySQL.")

    except mysql.connector.Error as err:
        print(f"❌ Erro no MySQL: {err}")
    finally:
        if "conn" in locals() and conn.is_connected():
            cursor.close()
            conn.close()


def rodar_etl(data_inicio_utc="2026-07-01T00:00:00Z"):
    if not TOKEN:
        print("❌ Defina TRANSDATA_TOKEN no .env (ou use main.py com OAuth).")
        return

    endpoint_url = f"{BASE_URL}/encerrante"
    ancora_atual = data_inicio_utc
    total_coletado = 0

    print(f"🌐 Conectando em: {endpoint_url}")
    headers = {"Content-Type": "application/json"}

    while True:
        params = {"access_token": TOKEN, "mindate": ancora_atual}
        response = requests.get(endpoint_url, headers=headers, params=params, timeout=30)

        if response.status_code in [401, 403]:
            params = {"token": TOKEN, "mindate": ancora_atual}
            response = requests.get(endpoint_url, headers=headers, params=params, timeout=30)

        print(f"📡 Status Code: {response.status_code}")

        if response.status_code != 200:
            print(f"❌ Erro na API ({response.status_code}): {response.text[:300]}")
            break

        lote = response.json()
        elementos = lote.get("items", lote) if isinstance(lote, dict) else lote
        qtd = len(elementos)

        if qtd == 0:
            print("🏁 Carga finalizada.")
            break

        print(f"📦 Lote de {qtd} registros recebido!")
        salvar_encerrantes_mysql(elementos)

        total_coletado += qtd
        ultimo_item = elementos[-1]
        ancora_atual = ultimo_item.get("dataHora", ultimo_item.get("data", ancora_atual))
        time.sleep(0.5)

    print(f"\n🎉 Processo finalizado. Total: {total_coletado}")


if __name__ == "__main__":
    rodar_etl()
