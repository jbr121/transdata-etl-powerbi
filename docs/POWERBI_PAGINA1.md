# Power BI — Página 1 (Visão Geral)

Guia rápido para fechar **1 página boa** do dashboard (30–45 min se já tiveres o gráfico de acessos).

## Objetivo da página

**Monitor de Acessos / Operação — Visão Geral**

| Visual | Campos |
|---|---|
| Cartão 1 | Contagem de `Transacao` (`tb_acessos`) |
| Cartão 2 | Soma de `ValorUsado` (`tb_acessos`) |
| Cartão 3 | Contagem de linhas de `tb_viagens` |
| Cartão 4 | Contagem distinta de `operatorid` |
| Gráfico colunas | Contagem `Transacao` por data (o que já fizeste) |
| Barras | Contagem `Transacao` por `operator_nome` |
| Segmentador | `operator_nome` |

## Medidas DAX (cria tabela `Medidas`)

```dax
Total Transacoes = COUNT(tb_acessos[Transacao])

Valor Usado = SUM(tb_acessos[ValorUsado])

Total Viagens = COUNTROWS(tb_viagens)

Operadoras Ativas = DISTINCTCOUNT(tb_acessos[operatorid])
```

## Passos

1. Vista de relatório → nova página → renomeia para `Visao Geral`
2. Insere 4 **Cartões** com as medidas acima
3. Copia o gráfico diário que já tens (Ctrl+C / Ctrl+V)
4. Novo gráfico de barras: eixo `operator_nome`, valor Contagem de `Transacao`
5. Segmentador com `operator_nome`
6. Título da página: `Monitor Transporte — Acessos Diarios`

## Exportar print para o GitHub

1. Com a página aberta, `Win + Shift + S` (recorte)
2. Guarda como: `docs/dashboard-visao-geral.png`
3. Atualiza o README (já tem o bloco preparado)

## Relacionamentos mínimos (se ainda não tiveres)

- `tb_acessos[ProdutoID]` → `tb_produtos[ProdutoID]` (muitos para 1)
- `tb_produtos[FamiliaID]` → `tb_familias[FamiliaID]`
- Todas as factos partilham `operatorid` / `operator_nome` (podes filtrar sem relação formal no início)
