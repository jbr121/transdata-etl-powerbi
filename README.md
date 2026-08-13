# Pipeline Transdata → MySQL → Painel Web / Power BI

Pipeline ETL em Python para extrair dados operacionais da API Atlas Transdata (OAuth 2.0), gravar em MySQL com **carga incremental** e disponibilizar indicadores no Power BI ou em painel web interno.

Repo: https://github.com/jbr121/transdata-etl-powerbi

## O que este projeto faz

```text
[ API Atlas Transdata ] ── OAuth 2.0 ──► [ Python ETL (main.py) ]
                                                    │
                                         factos: INCREMENTAL
                                         cadastros: FULL
                                                    ▼
[ Power BI / Painel web ] ◄──── MySQL ──── [ db_transdata ]
```

- Autenticação **OAuth 2.0** (`client_credentials`)
- Extração paginada por âncora de data
- Suporte a múltiplas operadoras (`ITJ-1`, `ITJ-2`, `ITJ-3`)
- **Carga incremental** nos factos + **full** nos cadastros
- **Retry HTTP** automático (rede / 429 / 5xx)
- Validação do `.env` antes de correr
- Logs em `logs/etl_YYYYMMDD.log`
- Script para agendar no Windows (`scripts/run_etl.bat`)
- Painel web interno simples, com filtros e indicadores operacionais

## Dashboard (Power BI)

Página: **Visão Geral** — acessos diários, valor usado e comparativo por operadora.

![Dashboard Visão Geral — acessos diários](docs/dashboard-visao-geral.jpg)

> Print do dashboard em `docs/dashboard-visao-geral.jpg`.  
> Guia: [`docs/POWERBI_PAGINA1.md`](docs/POWERBI_PAGINA1.md)

## Painel web interno

Para usuários que precisam apenas consultar os indicadores, o projeto inclui um painel web interno:

- filtros por período e operadora;
- filtros por tipo de cartão e produto;
- transações, valor usado, viagens e operadoras ativas;
- análise diária, por operadora e por tipo de cartão;
- tabelas de resumo diário, operadoras e produtos mais utilizados;
- revisão antifraude de cartão escolar e gratuito/idoso;
- mapa de calor, arrecadação por hora e quedas de movimento;
- monitoramento da saúde do ETL;
- acesso direto pelo navegador na rede interna.

Guia de instalação e acesso pela rede da empresa: [`docs/PAINEL_WEB_INTERNO.md`](docs/PAINEL_WEB_INTERNO.md).  
Evolução do painel: [`docs/EVOLUCAO.md`](docs/EVOLUCAO.md).  
Problemas resolvidos: [`docs/PROBLEMAS_RESOLVIDOS.md`](docs/PROBLEMAS_RESOLVIDOS.md).

## Stack

| Tecnologia | Uso |
|---|---|
| Python 3 | ETL e integração |
| Requests | HTTP + retries |
| Pandas + SQLAlchemy | Transformação e carga |
| MySQL | Armazenamento |
| Power BI | Visualização |
| python-dotenv | Configuração segura |
| Flask + Waitress | Painel web interno |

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

### Painel web interno

Depois de configurar `DASHBOARD_HOST` e `DASHBOARD_PORT` no `.env`:

```bash
.\scripts\run_dashboard.bat
```

Acesse `http://localhost:5050`. Páginas internas:

- `/operacao` — movimento e linhas
- `/revisao-cartao-estudante` e `/revisao-cartao-idoso` — alertas
- `/saude-etl` — última coleta por operadora

Para outros computadores da rede, veja [`docs/PAINEL_WEB_INTERNO.md`](docs/PAINEL_WEB_INTERNO.md).

Resumo diário em arquivo (e e-mail opcional):

```bash
.\scripts\run_daily_summary.bat
```

## Estrutura

```text
├── main.py
├── dashboard.py            # Painel web interno
├── requirements.txt
├── .env.example
├── scripts/
│   ├── run_etl.bat
│   ├── run_dashboard.bat
│   └── run_daily_summary.bat
├── sql/schema.sql
├── docs/
│   ├── POWERBI_PAGINA1.md
│   ├── AGENDAR_WINDOWS.md
│   ├── PAINEL_WEB_INTERNO.md
│   ├── EVOLUCAO.md
│   ├── PROBLEMAS_RESOLVIDOS.md
│   └── dashboard-visao-geral.jpg
├── templates/               # Telas do painel
├── static/                  # Estilos do painel
└── logs/                    # Logs gerados em runtime
```

## Segurança

Secrets ficam só no `.env` local (não versionado).

## Autor

Auxiliar de TI em transição para desenvolvimento / dados.  
Aberto a oportunidades de **programador júnior** ou **analista de dados júnior**.
