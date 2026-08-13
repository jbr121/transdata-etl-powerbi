# Evolução do painel

O que o sistema faz além do ETL e do Power BI.

## Páginas

| URL | Uso |
|---|---|
| `/` | Visão geral: cards, filtros, gráficos e tabelas |
| `/operacao` | Mapa de calor, arrecadação por hora, ranking de linhas, quedas de movimento |
| `/revisao-cartao-estudante` | Alertas do cartão Escolar |
| `/revisao-cartao-idoso` | Alertas do cartão Gratuito/idoso |
| `/saude-etl` | Última coleta por operadora e log do dia |

## Alertas antifraude (revisão humana)

- Fora do horário configurado
- Uso em sábado/domingo
- Validações muito próximas
- Volume diário elevado
- Muitos turnos no mesmo dia
- Série usada só no fim de semana
- Ranking de risco (score) e status: pendente, revisado, ignorado, suspeito
- Exportação CSV para abrir no Excel

O status fica em `data/reviews.sqlite` (local, não vai para o Git).

## Rotina sugerida

1. ETL às 06:00 (`scripts/run_etl.bat`)
2. Resumo diário às 07:00 (`scripts/run_daily_summary.bat`)
3. Painel no logon (`scripts/register_dashboard_task.ps1`)

O resumo grava `logs/resumo_YYYYMMDD.txt`. Se `SMTP_HOST` e `SUMMARY_EMAIL` estiverem no `.env`, também envia e-mail.

## O que não foi feito de propósito

- Login: o painel permanece interno, protegido pelo firewall da rede local.
- WhatsApp: exigiria API externa e token.
- Nome/documento do estudante: a API de acessos não entrega o número físico do cartão.
- Dados fictícios públicos: o repositório documenta o fluxo; dados reais ficam só no MySQL local.
