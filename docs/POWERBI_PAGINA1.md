# Power BI — Página 1 (Visão Geral)

Guia rápido para fechar **1 página boa** do dashboard.

## Objetivo da página

**Monitor de Acessos / Operação — Visão Geral**

| Visual | Campos |
|---|---|
| Cartão 1 | `Total_Transacoes` |
| Cartão 2 | `Valor_Usado` |
| Cartão 3 | `Total_Viagens` |
| Cartão 4 | `Operadoras_Ativas` |
| Gráfico colunas | Contagem `Transacao` por data |
| Barras | `Total_Transacoes` por `operator_nome` |
| Segmentador | `operator_nome` |

## Medidas DAX (tabela `_medidas`)

```dax
Total_Transacoes = COUNTA('tb_acessos'[Transacao])
Valor_Usado = SUM('tb_acessos'[ValorUsado])
Total_Viagens = COUNTROWS('tb_viagens')
Operadoras_Ativas = DISTINCTCOUNT('tb_acessos'[operatorid])
```

## Print para o GitHub

Guarda o print como:

`docs/dashboard-visao-geral.jpg`
