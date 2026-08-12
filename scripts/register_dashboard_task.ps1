<#
Registra o painel web para iniciar automaticamente quando o usuário atual entra no Windows.
Execute uma vez no PowerShell:
  .\scripts\register_dashboard_task.ps1
#>

$projectRoot = Split-Path $PSScriptRoot -Parent
$batchFile = Join-Path $PSScriptRoot "run_dashboard.bat"
$taskName = "Transdata Painel Web"

$action = New-ScheduledTaskAction `
    -Execute "$env:SystemRoot\System32\cmd.exe" `
    -Argument "/d /c call `"$batchFile`"" `
    -WorkingDirectory $projectRoot
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$principal = New-ScheduledTaskPrincipal `
    -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive `
    -RunLevel Limited

Register-ScheduledTask `
    -TaskName $taskName `
    -Action $action `
    -Trigger $trigger `
    -Principal $principal `
    -Description "Inicia o painel web interno Transdata" `
    -Force | Out-Null

Write-Host "Tarefa '$taskName' registrada. Ela iniciará no próximo login."
