# Pipeline Transdata → MySQL → Power BI

Pipeline ETL em Python para extrair dados operacionais da API Atlas Transdata (OAuth 2.0), gravar em MySQL com **carga incremental** e alimentar dashboards no Power BI.

Projeto desenvolvido no contexto de suporte de TI / dados de transporte público, com foco em automação e análise.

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
- **Carga incremental** nos factos (apaga a janela `>= DATA_INICIAL` e faz append)
- **Carga full** nos cadastros (replace)
- Credenciais fora do código (`.env`)

## Dashboard (Power BI)

Página em construção: **Visão Geral** — acessos diários, valor usado e comparativo por operadora.

![Dashboard Visão Geral — acessos diários](docs/dashboard-visao-geral.png)

> Se a imagem não aparecer, grava o print em `docs/dashboard-visao-geral.png` (ver `docs/COMO_ADICIONAR_PRINT.md`).  
> Guia da página: [`docs/POWERBI_PAGINA1.md`](docs/POWERBI_PAGINA1.md)

### Insight já obtido
- Volume diário de transações tipicamente entre ~3.000 e ~4.000
- Quedas periódicas compatíveis com fins de semana / dias sem operação

## Stack

| Tecnologia | Uso |
|---|---|
| Python 3 | ETL e integração |
| Requests | Chamadas HTTP à API |
| Pandas + SQLAlchemy | Transformação e carga |
| MySQL | Armazenamento |
| Power BI | Visualização |
| python-dotenv | Configuração segura |

## Tabelas geradas

| Tabela | Tipo de carga | Conteúdo |
|---|---|---|
| `tb_encerrantes` | Incremental | Gatherings / encerrantes |
| `tb_turnos` | Incremental | Turnos (shifts) |
| `tb_acessos` | Incremental | Acessos de turno |
| `tb_viagens` | Incremental | Viagens |
| `tb_caixas` | Incremental | Relatório de caixa |
| `tb_linhas`, `tb_produtos`, `tb_tarifas`, ... | Full | Cadastros |

## Como executar

### 1. Pré-requisitos

- Python 3.10+
- MySQL local com a base `db_transdata`
- Credenciais da API Transdata (Client ID / Secret)

### 2. Instalação

```bash
git clone https://github.com/SEU_USUARIO/transdata-etl-powerbi.git
cd transdata-etl-powerbi
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configurar ambiente

```bash
copy .env.example .env
```

Edite o `.env` e preencha `CLIENT_ID`, `CLIENT_SECRET`, `DB_URI` e `DATA_INICIAL`.

### 4. Correr o pipeline

```bash
python main.py
```

Na reexecução, os **factos** não são apagados por completo: só a janela a partir de `DATA_INICIAL` (por operadora) é recalculada.

### 5. Ligar ao Power BI

1. Abra o **Power BI Desktop**
2. **Obter dados** → **MySQL database**
3. Servidor: `localhost` | Base: `db_transdata`
4. Selecione as tabelas
5. Mode: **Importar**
6. Segue [`docs/POWERBI_PAGINA1.md`](docs/POWERBI_PAGINA1.md) para montar a página

## Estrutura do repositório

```text
├── main.py                 # Pipeline principal (OAuth + export + MySQL)
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── DOCUMENTACAO_REGISTRO.md
└── docs/
    ├── POWERBI_PAGINA1.md
    ├── COMO_ADICIONAR_PRINT.md
    └── dashboard-visao-geral.png   # teu print do Power BI
```

## Aprendizados / competências demonstradas

- Consumo de API REST com autenticação OAuth 2.0
- Paginação e tratamento de erros HTTP
- ETL com Pandas e carga incremental em MySQL
- Separação de secrets (`.env` + `.gitignore`)
- Integração com Power BI via MySQL

## Segurança

Este repositório **não** contém tokens nem secrets. Use sempre o `.env` local (ignorado pelo Git).

## Autor

Auxiliar de TI em transição para desenvolvimento / dados.  
Aberto a oportunidades de **programador júnior**, suporte a sistemas ou análise de dados.
