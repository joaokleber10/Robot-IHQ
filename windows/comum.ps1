# Caminhos usados pelos scripts do Robô IHQ no Windows.
$ErrorActionPreference = "Stop"
$Raiz     = Split-Path -Parent $PSScriptRoot
$Backend  = Join-Path $Raiz "backend"
$Frontend = Join-Path $Raiz "frontend"
$Venv     = Join-Path $Backend ".venv"
$Python   = Join-Path $Venv "Scripts\python.exe"
$Dados    = Join-Path $Backend "dados"
$Logs     = Join-Path $Backend "logs"
$Pids     = Join-Path $Dados "processos.json"
$Porta    = if ($env:PORTA_PAINEL) { $env:PORTA_PAINEL } else { "8000" }
