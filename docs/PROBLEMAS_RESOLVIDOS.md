# Problemas resolvidos neste projeto

Registro das falhas reais enfrentadas na implantação, útil para portfólio e para a operação.

## API Transdata

- Chamada com `operator=ITJ-1` na URL do encerrante retornava **404**. A coleta passou a usar o endpoint com `mindate` e o token no header.
- Paginação grande exige âncora de data; sem isso a extração travava ou repetia páginas.

## Git e publicação

- Git antigo no Windows rejeitava `git commit --trailer`. O commit foi feito com `write-tree` / `commit-tree`.
- Push via senha de conta não funciona; GitHub exige Personal Access Token.
- `.env`, logs e dados locais ficam fora do repositório.

## Painel web

- Porta **5000** já estava em uso por outro projeto; o painel usa **5050**.
- Índice em colunas `TEXT` estourou o limite de 3072 bytes do MySQL. Índices passaram a usar prefixo (`operatorid(20)`, `DataMov(19)`).
- Criar índice com o MySQL ocupado travava a inicialização; a criação agora ignora o bloqueio e registra aviso.
- O card de **viagens** misturava total geral com filtro de produto. Viagens só aparecem sem filtro de cartão.
- `NumSerie` de `tb_acessos` **não** é o número impresso do cartão e **não** casa com `tb_estudantes.card.physicalnumber`. O painel mostra a série interna e deixa isso explícito.
- Caracteres especiais quebravam o console Windows; logs usam UTF-8 com `errors=replace`.

## Operação

- ITJ-3 (Praiana Itapema) teve poucos registros e só em uma data. A página **Saúde do ETL** aponta operadora atrasada.
- Filtros de produto/família vazios ocorriam porque o cadastro tem itens sem transação; os dropdowns listam só o que aparece em `tb_acessos`.
