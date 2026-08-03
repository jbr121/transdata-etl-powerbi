# Registo do Projeto — Pipeline Transdata → MySQL → Power BI

**Autor:** Auxiliar de TI  
**Período:** Julho 2026  
**Objetivo:** Automatizar a extração de dados operacionais de transporte público (API Atlas Transdata), armazenar em MySQL e visualizar no Power BI.  
**Contexto:** Projeto técnico desenvolvido para evolução profissional (programador júnior / analista de dados júnior).

---

## 1. Resumo executivo

Foi construído um pipeline ETL (Extract, Transform, Load) em Python que:

1. Autentica na API Atlas Transdata via **OAuth 2.0** (`client_credentials`)
2. Extrai dados de várias operadoras (`ITJ-1`, `ITJ-2`, `ITJ-3`) com **paginação por âncora de data**
3. Grava os resultados em tabelas **MySQL** (`db_transdata`)
4. Alimenta um dashboard no **Power BI Desktop**
5. Foi versionado e publicado no **GitHub** (credenciais fora do código)

---

## 2. Arquitetura

```text
[ API Atlas Transdata ]
          │
          │  OAuth 2.0 + REST (export)
          ▼
[ Script Python — main.py ]
          │
          │  Pandas + SQLAlchemy
          ▼
[ MySQL — db_transdata ]
          │
          │  Conexão MySQL / ODBC
          ▼
[ Power BI Desktop — Dashboard ]
```

---

## 3. Stack tecnológica

| Tecnologia | Função |
|---|---|
| Python 3 | Linguagem do ETL |
| Requests | Chamadas HTTP à API |
| python-dotenv | Credenciais em `.env` |
| Pandas | Normalização / transformação dos JSON |
| SQLAlchemy + PyMySQL | Carga no MySQL |
| MySQL | Base de dados local |
| Power BI Desktop | Visualização e análise |
| Git + GitHub | Versionamento e portfólio |

---

## 4. O que foi feito (histórico)

### 4.1 Integração com a API Transdata
- Estudo da autenticação OAuth 2.0 (discovery OIDC + fallback do token endpoint)
- Identificação dos endpoints de **export** por sistema/operadora
- Tratamento de respostas HTTP (200, 204, erros)
- Paginação por âncora (`startdate` / campos de data do último registo)
- Suporte às 3 operadoras:
  - `ITJ-1` — Viação Praiana Ltda
  - `ITJ-2` — Camboriú Transportes e Turismo
  - `ITJ-3` — Viação Praiana Itapema

### 4.2 Pipeline ETL (`main.py`)
Script principal com:
- Leitura de configuração via `.env`
- Geração dinâmica de token
- Extração paginada de endpoints operacionais
- Extração de cadastros (linhas, produtos, famílias, tarifas, etc.)
- Marcação de cada registo com `operatorid` e `operator_nome`
- Gravação em MySQL com **carga incremental** nos factos (DELETE da janela + APPEND)
- Cadastros com carga **full** (`replace`)
- Conversão de campos JSON (dict/list) para texto, evitando erro de carga

### 4.3 Base de dados MySQL
Base: `db_transdata`  
Tabelas utilizadas / geradas (conforme pipeline e Power BI):

| Tabela | Tipo | Conteúdo |
|---|---|---|
| `tb_acessos` | Facto | Acessos/transações de turno |
| `tb_viagens` | Facto | Viagens (início/fim, km, sentido) |
| `tb_encerrantes` | Facto | Encerrantes / gatherings |
| `tb_caixas` | Facto | Relatórios de caixa / vendas |
| `tb_linhas` | Dimensão | Cadastro de linhas |
| `tb_produtos` | Dimensão | Produtos / tarifas |
| `tb_familias` | Dimensão | Famílias de produto |
| `tb_eventos` | Dimensão | Tipos de evento |
| `tb_estudantes` | Cadastro | Dados de estudantes (quando disponível) |

### 4.4 Segurança e boas práticas
- Remoção de secrets do código-fonte
- Uso de `.env` local (não versionado)
- Criação de `.env.example` para documentação
- `.gitignore` configurado (`.env`, venv, logs, etc.)
- Publicação segura no GitHub sem credenciais

### 4.5 Power BI
- Conexão estabelecida ao MySQL `db_transdata`
- Importação das tabelas no modelo
- Criação do primeiro gráfico analítico:
  - **Contagem de Transação por Ano / Trimestre / Mês / Dia**
  - Fonte: acessos diários (`tb_acessos`)
  - Período observado: final de junho a julho/2026
  - Insight inicial: volume diário elevado (~3.000–4.000 transações) com quedas periódicas (prováveis fins de semana / dias sem operação)

### 4.6 GitHub / Portfólio
- Repositório inicializado
- README de portfólio criado
- Projeto publicado no GitHub para evidência de evolução técnica

---

## 5. Problemas encontrados e soluções

| Problema | Solução |
|---|---|
| Erro 404 com parâmetro `operator` incorreto na URL | Ajuste do endpoint para o padrão oficial de export da API (`/api/export/.../operator/{operatorid}/...`) |
| Credenciais no código (risco ao publicar) | Migração para `.env` + `.gitignore` |
| JSON aninhado a falhar no MySQL | Serialização de dict/list com `json.dumps` antes do `to_sql` |
| Demora a montar visuais no Power BI | Estratégia de copiar visuais e reutilizar eixos de data |

---

## 6. Como executar o pipeline (registo operacional)

```bash
# 1) Ambiente
pip install -r requirements.txt

# 2) Configurar credenciais
copy .env.example .env
# Preencher CLIENT_ID, CLIENT_SECRET, DB_URI, etc.

# 3) Extrair e gravar no MySQL
python main.py

# 4) Atualizar no Power BI
# Power BI Desktop → Atualizar
```

---

## 7. Estado atual do projeto

| Item | Estado |
|---|---|
| ETL Python funcional | Concluído |
| Carga incremental (factos) + full (cadastros) | Concluído |
| MySQL populado | Concluído |
| Ligação Power BI | Concluído |
| 1º gráfico (acessos diários) | Concluído |
| Guia Página 1 + slot de print no README | Concluído |
| Relacionamentos completos do modelo | Em andamento |
| Dashboard com 3 páginas | Pendente (Página 1 em docs/) |
| Medidas DAX formalizadas | Concluído (rascunho em docs/) |
| Limpeza do repo (remoção do protótipo legado) | Concluído |
| Publicação GitHub | Concluído |

---

## 8. Próximos passos sugeridos

1. Finalizar relacionamentos no modelo Power BI  
2. Criar medidas DAX (Total Transações, Valor Usado, Viagens, etc.)  
3. Montar Página 1 — Visão Geral (4 cartões + 2 gráficos)  
4. Páginas Por Linha e Por Operadora  
5. Guardar `.pbix` com nome definitivo e print para portfólio/LinkedIn  

---

## 9. Competências demonstradas

- Consumo de API REST com OAuth 2.0  
- ETL com Python (paginação, tratamento de erros, carga em SQL)  
- Modelagem básica para BI (factos vs dimensões)  
- Power BI (conexão MySQL, hierarquia de data, gráfico de colunas)  
- Git/GitHub e higiene de secrets  
- Documentação técnica de projeto  

---

## 10. Texto curto para registo interno / LinkedIn

> Desenvolvi um pipeline ETL em Python para integrar a API Atlas Transdata (OAuth 2.0) com MySQL e Power BI. O processo autentica, extrai dados operacionais de múltiplas operadoras com paginação por âncora, grava em base relacional e permite análise de acessos/viagens no Power BI. O código foi versionado no GitHub com credenciais protegidas via `.env`.

---

*Documento gerado para registo de atividades e evolução profissional — Julho 2026.*
