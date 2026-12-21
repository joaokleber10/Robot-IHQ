# Caminhos usados pelos scripts do Robô IHQ no Windows.
# Dois jeitos de rodar:
#  - instalado pelo "RoboIHQ-Setup.exe": Python próprio em <programa>\python, dados em C:\ProgramData\Robo IHQ;
#  - pelo código (Instalar.bat): venv em backend\.venv e dados em backend\dados.
$ErrorActionPreference = "Stop"
# Windows PowerShell 5.1 chamado de dentro do PowerShell 7 herda os módulos do 7 e quebra (ex.: unidade Cert:).
if ($PSVersionTable.PSVersion.Major -le 5 -and $env:PSModulePath) {
    $env:PSModulePath = ($env:PSModulePath -split ';' |
        Where-Object { $_ -and $_ -notmatch '\\PowerShell\\7' -and $_ -notmatch '\\Documents\\PowerShell\\' }) -join ';'
}
$Raiz     = Split-Path -Parent $PSScriptRoot
$Backend  = Join-Path $Raiz "backend"
$Frontend = Join-Path $Raiz "frontend"
$Porta    = if ($env:PORTA_PAINEL) { $env:PORTA_PAINEL } else { "8000" }
$Instalado = Test-Path (Join-Path $Raiz "python\python.exe")

if ($Instalado) {
    $Python     = Join-Path $Raiz "python\python.exe"
    $PastaDados = Join-Path $env:ProgramData "Robo IHQ"
    $Dados      = Join-Path $PastaDados "dados"
    $Logs       = Join-Path $PastaDados "logs"
    $EnvArquivo = Join-Path $PastaDados ".env"
    # O programa lê tudo daqui (os processos filhos herdam estas variáveis)
    $env:ROBO_IHQ_ENV = $EnvArquivo
    $env:DADOS_DIR    = $Dados
    $env:LOGS_DIR     = $Logs
    $env:PERFIL_DIR   = Join-Path $PastaDados "perfil_navegador"
    $env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $Raiz "navegador"
} else {
    $Venv       = Join-Path $Backend ".venv"
    $Python     = Join-Path $Venv "Scripts\python.exe"
    $Dados      = Join-Path $Backend "dados"
    $Logs       = Join-Path $Backend "logs"
    $EnvArquivo = Join-Path $Raiz ".env"
}
$Pids     = Join-Path $Dados "processos.json"
$Tls      = Join-Path $Dados "tls"   # certificado HTTPS do painel (painel.crt e painel.key)

# Cria o certificado HTTPS do painel se ainda não existir (vale para este PC, localhost e os IPs dele).
function Garantir-Certificado {
    Push-Location $Backend
    try { & $Python -m app.certificado $Tls $env:COMPUTERNAME } finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { throw "Não consegui criar o certificado HTTPS do painel." }
}

# Pergunta à API se ela está no ar. Devolve a resposta do /health ou $null.
# Aceita o certificado próprio do painel só nesta conferência local.
function Testar-Api {
    $extra = @{}
    if ($PSVersionTable.PSVersion.Major -ge 6) { $extra.SkipCertificateCheck = $true }
    else {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        [Net.ServicePointManager]::ServerCertificateValidationCallback = { $true }
    }
    try { return Invoke-RestMethod "https://127.0.0.1:$Porta/api/v1/health" -TimeoutSec 2 @extra } catch { return $null }
}

# Raiz confiável da máquina (sem depender da unidade Cert:)
function Abrir-RaizMaquina {
    $loja = New-Object Security.Cryptography.X509Certificates.X509Store "Root", "LocalMachine"
    $loja.Open("ReadWrite")
    return $loja
}
