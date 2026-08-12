<#
Libera o painel somente para computadores da rede local.
Execute uma vez no PowerShell COMO ADMINISTRADOR:
  .\scripts\enable_dashboard_firewall.ps1
#>

#Requires -RunAsAdministrator

$projectRoot = Split-Path $PSScriptRoot -Parent
$envFile = Join-Path $projectRoot ".env"
$ruleName = "Transdata Painel Interno"
$port = 5050

if (Test-Path $envFile) {
    $portLine = Get-Content $envFile | Where-Object { $_ -match "^\s*DASHBOARD_PORT\s*=" } | Select-Object -First 1
    if ($portLine) {
        $port = [int](($portLine -split "=", 2)[1].Trim())
    }
}

Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue |
    Remove-NetFirewallRule -ErrorAction SilentlyContinue

New-NetFirewallRule `
    -DisplayName $ruleName `
    -Direction Inbound `
    -Action Allow `
    -Protocol TCP `
    -LocalPort $port `
    -Profile Private `
    -RemoteAddress LocalSubnet | Out-Null

Write-Host "Firewall liberado para o painel na porta $port, somente na rede local."
