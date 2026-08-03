# Pipeline Transdata → MySQL → Power BI

Pipeline ETL em Python para extrair dados operacionais da API Atlas Transdata (OAuth 2.0), gravar em MySQL com **carga incremental** e alimentar dashboards no Power BI.

Repo: https://github.com/jbr121/transdata-etl-powerbi

## O que este projeto faz

```text
[ API Atlas Transdata ] ── OAuth 2.0 ──► [ Python ETL (main.py) ]
                                                    │
                                         factos: INCREMENTAL
                                         cadastros: FULL
                                                    ▼
[ Power BI Desktop ] ◄──── MySQL ──── [ db_transdata ]
```

- Autenticação **OAuth 2.0** (`client_credentials`)
- Extração paginada por âncora de data
- Suporte a múltiplas operadoras (`ITJ-1`, `ITJ-2`, `ITJ-3`)
- **Carga incremental** nos factos + **full** nos cadastros
- **Retry HTTP** automático (rede / 429 / 5xx)
- Validação do `.env` antes de correr
- Logs em `logs/etl_YYYYMMDD.log`
- Script para agendar no Windows (`scripts/run_etl.bat`)

## Dashboard (Power BI)

Página: **Visão Geral** — acessos diários, valor usado e comparativo por operadora.

![Dashboard Visão Geral — acessos diários](docs/dashboard-visao-geral.png)

> Se a imagem não aparecer, grava o print em `docs/dashboard-visao-geral.png`.  
> Guia: [`docs/POWERBI_PAGINA1.md`](docs/POWERBI_PAGINA1.md)

## Stack

| Tecnologia | Uso |
|---|---|
| Python 3 | ETL e integração |
| Requests | HTTP + retries |
| Pandas + SQLAlchemy | Transformação e carga |
| MySQL | Armazenamento |
| Power BI | Visualização |
| python-dotenv | Configuração segura |

## Como executar

```bash
git clone https://github.com/jbr121/transdata-etl-powerbi.git
cd transdata-etl-powerbi
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Edite o `.env` com `CLIENT_ID`, `CLIENT_SECRET`, `DB_URI` e `DATA_INICIAL`.

Crie a base (opcional):

```bash
mysql -u root < sql/schema.sql
```

Corra o pipeline:

```bash
python main.py
```

Ou:

```bash
.\scripts\run_etl.bat
```

Agendar diariamente: [`docs/AGENDAR_WINDOWS.md`](docs/AGENDAR_WINDOWS.md)

## Estrutura

```text
├── main.py
├── requirements.txt
├── .env.example
├── scripts/run_etl.bat
├── sql/schema.sql
├── docs/
│   ├── POWERBI_PAGINA1.md
│   ├── AGENDAR_WINDOWS.md
│   └── dashboard-visao-geral.png
└── logs/                    # gerado em runtime (ignorado no Git)
```

## Segurança

Secrets ficam só no `.env` local (não versionado).

## Autor

Auxiliar de TI em transição para desenvolvimento / dados.  
Aberto a oportunidades de **programador júnior** ou **analista de dados júnior**.
