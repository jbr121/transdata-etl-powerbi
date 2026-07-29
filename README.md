# Pipeline Transdata → MySQL → Power BI

Pipeline ETL em Python para extrair dados operacionais da API Atlas Transdata (OAuth 2.0), gravar em MySQL e alimentar dashboards no Power BI.

Projeto desenvolvido no contexto de suporte de TI / dados de transporte público, com foco em automação e análise.

## O que este projeto faz

```text
[ API Atlas Transdata ] ── OAuth 2.0 ──► [ Python ETL (main.py) ]
                                                    │
                                                    ▼
[ Power BI Desktop ] ◄──── MySQL ──── [ db_transdata ]
```

- Autenticação **OAuth 2.0** (`client_credentials`)
- Extração paginada por âncora de data (`startdate`)
- Suporte a múltiplas operadoras (`ITJ-1`, `ITJ-2`, `ITJ-3`)
- Gravação em tabelas MySQL prontas para o Power BI
- Credenciais fora do código (ficheiro `.env`)

## Stack

| Tecnologia | Uso |
|---|---|
| Python 3 | ETL e integração |
| Requests | Chamadas HTTP à API |
| Pandas + SQLAlchemy | Transformação e carga |
| MySQL | Armazenamento |
| Power BI | Visualização |
| python-dotenv | Configuração segura |

## Tabelas geradas (exemplos)

| Tabela | Conteúdo |
|---|---|
| `tb_encerrantes` | Gatherings / encerrantes |
| `tb_turnos` | Turnos (shifts) |
| `tb_acessos` | Acessos de turno |
| `tb_viagens` | Viagens |
| `tb_caixas` | Relatório de caixa |
| `tb_linhas`, `tb_produtos`, `tb_tarifas`, ... | Cadastros |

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
# Windows:
.venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configurar ambiente

```bash
copy .env.example .env
```

Edite o `.env` e preencha `CLIENT_ID`, `CLIENT_SECRET` e a `DB_URI`.

### 4. Correr o pipeline

```bash
python main.py
```

### 5. Ligar ao Power BI

1. Abra o **Power BI Desktop**
2. **Obter dados** → **MySQL database**
3. Servidor: `localhost` | Base: `db_transdata`
4. Selecione as tabelas (`tb_viagens`, `tb_encerrantes`, etc.)
5. Mode: **Importar** (recomendado para começar)

## Estrutura do repositório

```text
├── main.py           # Pipeline principal (OAuth + export + MySQL)
├── phyron.py         # Protótipo legado (referência)
├── requirements.txt
├── .env.example      # Modelo de variáveis (sem secrets)
├── .gitignore
└── README.md
```

## Aprendizados / competências demonstradas

- Consumo de API REST com autenticação OAuth 2.0
- Paginação e tratamento de erros HTTP
- ETL com Pandas e carga em banco relacional
- Separação de secrets (`.env` + `.gitignore`)
- Integração com Power BI via MySQL

## Segurança

Este repositório **não** contém tokens nem secrets. Use sempre o `.env` local (ignorado pelo Git).

## Autor

Auxiliar de TI em transição para desenvolvimento / dados.  
Aberto a oportunidades de **programador júnior**, suporte a sistemas ou análise de dados.
