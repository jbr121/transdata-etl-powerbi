# Arquitetura do projeto

## Visão geral

```text
API Atlas Transdata (OAuth 2.0)
        │
        ▼
   main.py (ETL)
   ├── factos: carga incremental
   ├── cadastros: full replace
   └── tb_resumo_diario: agregação diária
        │
        ▼
     MySQL (db_transdata)
        │
        ├──────────────┬─────────────────┐
        ▼              ▼                 ▼
   Power BI      painel/ (Flask)   daily_summary.py
   (opcional)     porta 5050         resumo + e-mail
```

## Módulos

| Módulo | Responsabilidade |
|---|---|
| `main.py` | Extração, transformação e carga no MySQL |
| `painel/app.py` | Aplicação Flask + Waitress |
| `painel/queries.py` | Consultas agregadas e alertas antifraude |
| `painel/reviews.py` | Status de revisão e histórico (SQLite) |
| `painel/auth.py` | Login opcional via `.env` |
| `scripts/daily_summary.py` | Resumo operacional diário |

## Datas no painel

- **Visão geral e operação** usam a data real do evento (`Data`), com fallback para `DataMov`.
- **Alertas antifraude** usam exclusivamente `Data` (horário da validação).

## Performance

- Tabela `tb_resumo_diario` acelera a visão geral quando não há filtro de produto/família.
- Cache em memória de 60 segundos no painel.
- Índices MySQL com prefixo em colunas TEXT.

## Segurança

- Credenciais da API e MySQL ficam no `.env` (não versionado).
- Login do painel é opcional (`DASHBOARD_USER` / `DASHBOARD_PASSWORD`).
- Alertas não expõem dados pessoais — apenas série interna (`NumSerie`).

## Testes e CI

```bash
pytest tests/ -q
```

GitHub Actions (`.github/workflows/ci.yml`) roda `compileall` + `pytest` a cada push.
