<#
Cria atalho na Area de Trabalho para abrir o painel web.
Execute uma vez:
  .\scripts\create_dashboard_shortcut.ps1
#>

$projectRoot = Split-Path $PSScriptRoot -Parent
$port = 5050
if (Test-Path (Join-Path $projectRoot ".env")) {
    $envLine = Get-Content (Join-Path $projectRoot ".env") | Where-Object { $_ -match '^DASHBOARD_PORT=' } | Select-Object -First 1
    if ($envLine -match 'DASHBOARD_PORT=(\d+)') {
        $port = [int]$Matches[1]
    }
}

$url = "http://localhost:$port"
$desktop = [Environment]::GetFolderPath("Desktop")
$shortcutPath = Join-Path $desktop "Painel Transdata.url"

@"
[InternetShortcut]
URL=$url
IconFile=$env:SystemRoot\System32\url.dll
IconIndex=0
"@ | Set-Content -Path $shortcutPath -Encoding ASCII

Write-Host "Atalho criado: $shortcutPath -> $url"
