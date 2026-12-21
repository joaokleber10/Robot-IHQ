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
$Tls      = Join-Path $Dados "tls"   # certificado HTTPS do painel (painel.crt e painel.key)
$Porta    = if ($env:PORTA_PAINEL) { $env:PORTA_PAINEL } else { "8000" }

# Cria o certificado HTTPS do painel se ainda não existir (vale para este PC, localhost e os IPs dele).
function Garantir-Certificado {
    Push-Location $Backend
    try { & $Python -m app.certificado $Tls $env:COMPUTERNAME } finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { throw "Não consegui criar o certificado HTTPS do painel." }
}
