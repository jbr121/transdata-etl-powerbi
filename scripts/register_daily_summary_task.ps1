<#
Registra o resumo diario para rodar todo dia as 07:00.
Execute uma vez no PowerShell (como administrador se necessario):
  .\scripts\register_daily_summary_task.ps1
#>

$projectRoot = Split-Path $PSScriptRoot -Parent
$batchFile = Join-Path $PSScriptRoot "run_daily_summary.bat"
$taskName = "Transdata Resumo Diario"

$action = New-ScheduledTaskAction `
    -Execute "$env:SystemRoot\System32\cmd.exe" `
    -Argument "/d /c call `"$batchFile`"" `
    -WorkingDirectory $projectRoot
$trigger = New-ScheduledTaskTrigger -Daily -At "07:00"
$principal = New-ScheduledTaskPrincipal `
    -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive `
    -RunLevel Limited

Register-ScheduledTask `
    -TaskName $taskName `
    -Action $action `
    -Trigger $trigger `
    -Principal $principal `
    -Description "Gera resumo operacional Transdata e envia e-mail se configurado" `
    -Force | Out-Null

Write-Host "Tarefa '$taskName' registrada para 07:00 diariamente."
