# Painel web interno

O painel substitui o uso diário do Power BI para consulta. Ele lê o MySQL já atualizado pelo ETL e não altera os dados.

A visão geral abre nos **últimos 7 dias** por padrão (pode mudar nos filtros).

## Primeiro acesso

1. Abra o `.env` local e adicione:

```env
DASHBOARD_HOST=0.0.0.0
DASHBOARD_PORT=5050
```

2. Instale as dependências:

```powershell
pip install -r requirements.txt
```

3. Inicie:

```powershell
.\scripts\run_dashboard.bat
```

4. No PC servidor, abra `http://localhost:5050`.
5. Por padrão o painel abre diretamente, sem login. Para exigir autenticação, defina no `.env`:

```env
DASHBOARD_USER=admin
DASHBOARD_PASSWORD=sua_senha
DASHBOARD_SECRET_KEY=chave-aleatoria
```

Atalho na área de trabalho:

```powershell
.\scripts\create_dashboard_shortcut.ps1
```

## Acesso por outro PC da empresa

O PC que executa o MySQL e o painel deve ficar ligado. Descubra o IP local:

```powershell
ipconfig
```

Em outro computador da mesma rede, abra:

```text
http://IP_DO_PC_SERVIDOR:5050
```

Exemplo: `http://192.168.1.50:5050`

## Liberar somente a rede local no Firewall

Execute uma vez o PowerShell como administrador no PC servidor:

```powershell
.\scripts\enable_dashboard_firewall.ps1
```

O script lê a porta configurada no `.env` e libera apenas computadores da rede local.
Não crie regra para internet pública e não redirecione a porta 5050 no roteador.

## Segurança e dados visíveis

O painel mostra apenas agregados operacionais:

- transações;
- valor usado;
- viagens;
- operadoras;
- evolução diária;
- categorias de cartão/produto.

Ele não lê nem exibe a tabela de estudantes ou dados pessoais.

Como o login é opcional, mantenha a regra do Firewall limitada a `LocalSubnet` e não exponha a porta 5050 para a internet.

## Rotina

1. O ETL agenda coleta diária às 06:00.
2. O painel continua aberto no PC servidor.
3. A equipe abre o link interno e filtra por operadora/período.
4. Páginas extras:
   - `http://localhost:5050/operacao`
   - `http://localhost:5050/revisao-cartao-estudante`
   - `http://localhost:5050/revisao-cartao-idoso`
   - `http://localhost:5050/saude-etl`
5. Resumo diário: `.\scripts\run_daily_summary.bat` (grava `logs/resumo_YYYYMMDD.txt`).
6. Agendar resumo às 07:00: `.\scripts\register_daily_summary_task.ps1`
7. Revisão antifraude: exportar CSV ou PDF pelos botões no topo da página.
8. Após o ETL, a tabela `tb_resumo_diario` acelera a visão geral do painel.

## Iniciar automaticamente após reiniciar o PC

Depois de confirmar que o painel abre corretamente, registre a tarefa de inicialização:

```powershell
.\scripts\register_dashboard_task.ps1
```

Ela cria a tarefa `Transdata Painel Web`, iniciada quando o usuário do PC servidor entra no Windows.

## Logs

Falhas do painel são gravadas em `logs/dashboard.log`.
