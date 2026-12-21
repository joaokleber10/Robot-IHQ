# Teste de ponta a ponta do instalador num Windows limpo (roda no GitHub, como administrador).
# Instala em silêncio, liga o robô, confere o painel em HTTPS e o navegador do robô, depois desinstala.
param([Parameter(Mandatory)][string]$Instalador)
$ErrorActionPreference = "Stop"
$App   = Join-Path $env:ProgramFiles "Robo IHQ"
$Dados = Join-Path $env:ProgramData "Robo IHQ"
function Falha($m) {
    foreach ($log in "$Dados\logs\configurar.log", "$env:TEMP\robo-ihq-setup.log") {
        if (Test-Path $log) { Write-Host "---- $log"; Get-Content $log -Tail 80 }
    }
    throw "TESTE FALHOU: $m"
}

Write-Host "== Instalando =="
$p = Start-Process $Instalador -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/TASKS=rede",
    "/LOG=$env:TEMP\robo-ihq-setup.log" -Wait -PassThru
if ($p.ExitCode -ne 0) { Get-Content "$env:TEMP\robo-ihq-setup.log" -Tail 60; Falha "instalador saiu com $($p.ExitCode)" }
if (Test-Path "$Dados\logs\configurar.log") {
    $cfg = Get-Content "$Dados\logs\configurar.log" -Raw
    if ($cfg -notmatch "Robô IHQ configurado|Rob. IHQ configurado") { Falha "configurar.ps1 não terminou" }
} else { Falha "configurar.ps1 não rodou" }
foreach ($f in "$App\python\python.exe", "$App\frontend\dist\index.html", "$App\windows\abrir.ps1", "$Dados\.env",
               "$Dados\dados\tls\painel.crt") {
    if (-not (Test-Path $f)) { Falha "faltou $f" }
}
$env_ = Get-Content "$Dados\.env" -Raw
if ($env_ -notmatch "(?m)^SESSION_SECRET=\S{40,}") { Falha ".env sem SESSION_SECRET" }
if ($env_ -notmatch "(?m)^ROBO_MODO=simulacao") { Falha ".env sem ROBO_MODO=simulacao" }
if (-not (Get-NetFirewallRule -DisplayName "Robo IHQ - painel" -ErrorAction SilentlyContinue)) { Falha "sem regra de firewall" }

Write-Host "== Ligando (Windows PowerShell 5.1, como o atalho) =="
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$App\windows\iniciar.ps1"
if ($LASTEXITCODE -ne 0) { Get-Content "$Dados\logs\api.log" -ErrorAction SilentlyContinue; Falha "iniciar.ps1" }

Write-Host "== Painel em HTTPS com certificado confiado neste PC =="
# Sem pular a conferência do certificado: o instalador deve ter posto o certificado do painel como confiável
$r = & powershell.exe -NoProfile -Command 'try { (Invoke-WebRequest https://localhost:8000/ -UseBasicParsing).StatusCode } catch { $_.Exception.ToString() }'
if ("$r".Trim() -ne "200") { Falha "painel não abriu em https://localhost:8000 ($r)" }
$h = & "$App\python\python.exe" -c "import urllib.request as u; print(u.urlopen('https://localhost:8000/api/v1/health').read().decode())"
Write-Host "health: $h"

Write-Host "== Navegador do robô =="
$env:PLAYWRIGHT_BROWSERS_PATH = "$App\navegador"
$v = & "$App\python\python.exe" -c "from playwright.sync_api import sync_playwright as s; p=s().start(); b=p.chromium.launch(); print(b.version); b.close(); p.stop()"
if ($LASTEXITCODE -ne 0) { Falha "Chromium não abriu" }
Write-Host "Chromium $v"

Write-Host "== Robô ligado =="
$pids = Get-Content "$Dados\dados\processos.json" -Raw | ConvertFrom-Json
if (-not (Get-Process -Id $pids.robo -ErrorAction SilentlyContinue)) { Get-Content "$Dados\logs\robo.log" -ErrorAction SilentlyContinue; Falha "processo do robô não está rodando" }

Write-Host "== Desinstalando =="
$p = Start-Process "$App\unins000.exe" -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait -PassThru
Start-Sleep 5
if (Get-Process -Id $pids.api -ErrorAction SilentlyContinue) { Falha "API continuou ligada depois de desinstalar" }
if (Get-NetFirewallRule -DisplayName "Robo IHQ - painel" -ErrorAction SilentlyContinue) { Falha "regra de firewall ficou" }
if (Test-Path "$App\python") { Falha "arquivos do programa ficaram" }
if (-not (Test-Path "$Dados\.env")) { Falha "a desinstalação apagou os dados (devem ficar)" }
Write-Host "TUDO OK" -ForegroundColor Green
