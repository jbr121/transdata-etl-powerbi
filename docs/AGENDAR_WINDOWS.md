# Agendar o ETL no Windows

O ETL corre automaticamente todos os dias às **06:00** através do Agendador de Tarefas.

## Tarefa configurada

| Item | Valor |
|---|---|
| Nome | `Transdata ETL MySQL` |
| Frequência | Diária, 06:00 |
| Comando | `cmd.exe /d /c call "...\scripts\run_etl.bat"` |
| Pasta de trabalho | raiz do projeto |
| Limite de execução | 3 horas |

O `run_etl.bat` usa o `.venv` se existir; caso contrário, o Python do sistema.

## Verificar o estado

```powershell
Get-ScheduledTaskInfo -TaskName "Transdata ETL MySQL"
```

`LastTaskResult = 0` significa execução bem-sucedida.

## Correr manualmente

```powershell
Start-ScheduledTask -TaskName "Transdata ETL MySQL"
```

ou

```powershell
cd "C:\Users\Setor de TI\Desktop\PROJETO POWER BI SQL TRANSDATA"
.\scripts\run_etl.bat
```

## Logs

Cada execução grava em `logs/etl_AAAAMMDD.log` (UTF-8).

Para ler no PowerShell sem quebrar acentos:

```powershell
[System.IO.File]::ReadAllLines("logs\etl_20260805.log", [System.Text.Encoding]::UTF8) | Select-Object -Last 20
```

## Requisitos

- O computador tem de estar ligado às 06:00
- O MySQL tem de estar a correr
- O ficheiro `.env` tem de ter `CLIENT_ID` e `CLIENT_SECRET` válidos

## Recriar a tarefa (se necessário)

```powershell
$bat = "C:\Users\Setor de TI\Desktop\PROJETO POWER BI SQL TRANSDATA\scripts\run_etl.bat"
$action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\cmd.exe" `
  -Argument "/d /c call `"$bat`"" `
  -WorkingDirectory "C:\Users\Setor de TI\Desktop\PROJETO POWER BI SQL TRANSDATA"
$trigger = New-ScheduledTaskTrigger -Daily -At "06:00"
Register-ScheduledTask -TaskName "Transdata ETL MySQL" -Action $action -Trigger $trigger -Force
```
