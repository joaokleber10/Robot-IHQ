# Gera o instalador do Robô IHQ (RoboIHQ-Setup-<versão>.exe) num Windows com Node.js 20+ e Inno Setup 6.
# Uso: powershell -ExecutionPolicy Bypass -File instalador\construir.ps1
# Resultado em saida\. O GitHub roda isto sozinho (workflow "Instalador do Windows").
param([string]$PythonVersao = "3.13.17")
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$Raiz     = Split-Path -Parent $PSScriptRoot
$Montagem = Join-Path $Raiz "montagem"
$Saida    = Join-Path $Raiz "saida"
$Tmp      = Join-Path ([IO.Path]::GetTempPath()) "robo-ihq-build"
$Versao   = (Get-Content (Join-Path $Raiz "frontend\package.json") -Raw | ConvertFrom-Json).version

function Passo($texto) { Write-Host "== $texto ==" -ForegroundColor Cyan }
function Conferir($oque) { if ($LASTEXITCODE -ne 0) { throw "$oque falhou (código $LASTEXITCODE)." } }

foreach ($p in $Montagem, $Saida, $Tmp) { if (Test-Path $p) { Remove-Item -Recurse -Force $p } }
New-Item -ItemType Directory -Force $Montagem, $Saida, $Tmp | Out-Null

Passo "Python $PythonVersao (pacote oficial do python.org distribuído pelo NuGet)"
$pacote = Join-Path $Tmp "python.zip"
Invoke-WebRequest "https://api.nuget.org/v3-flatcontainer/python/$PythonVersao/python.$PythonVersao.nupkg" -OutFile $pacote
Expand-Archive $pacote (Join-Path $Tmp "python")
Move-Item (Join-Path $Tmp "python\tools") (Join-Path $Montagem "python")
$Py = Join-Path $Montagem "python\python.exe"
& $Py -m pip install --disable-pip-version-check --no-warn-script-location --no-cache-dir `
    -r (Join-Path $Raiz "backend\requirements.txt")
Conferir "pip install"

Passo "Navegador do robô (Chromium do Playwright)"
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $Montagem "navegador"
& $Py -m playwright install chromium
Conferir "playwright install"

Passo "Painel"
Push-Location (Join-Path $Raiz "frontend")
try { npm ci; Conferir "npm ci"; npm run build; Conferir "npm run build" } finally { Pop-Location }

Passo "Código do robô"
robocopy (Join-Path $Raiz "backend") (Join-Path $Montagem "backend") /E /NFL /NDL /NJH /NJS `
    /XD .venv dados logs tests perfil_navegador .perfil_navegador __pycache__ .pytest_cache `
    /XF .env *.db *.pyc Dockerfile requirements-dev.txt | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Cópia do backend falhou." }
robocopy (Join-Path $Raiz "frontend\dist") (Join-Path $Montagem "frontend\dist") /E /NFL /NDL /NJH /NJS | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Cópia do painel falhou." }
New-Item -ItemType Directory -Force (Join-Path $Montagem "windows"), (Join-Path $Montagem "docs") | Out-Null
foreach ($s in "comum", "abrir", "iniciar", "parar", "configurar", "remover") {
    Copy-Item (Join-Path $Raiz "windows\$s.ps1") (Join-Path $Montagem "windows")
}
Copy-Item (Join-Path $Raiz ".env.exemplo") $Montagem
Copy-Item (Join-Path $Raiz "docs\manual-do-usuario.md") (Join-Path $Montagem "docs")
$global:LASTEXITCODE = 0

Passo "Instalador (Inno Setup)"
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
          "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Não achei o Inno Setup 6 (ISCC.exe). Instale com: winget install JRSoftware.InnoSetup" }
& $iscc "/DVersao=$Versao" "/DMontagem=$Montagem" (Join-Path $PSScriptRoot "RoboIHQ.iss")
Conferir "ISCC"
Get-ChildItem $Saida | ForEach-Object { Write-Host ("Pronto: {0} ({1:N0} MB)" -f $_.FullName, ($_.Length / 1MB)) -ForegroundColor Green }
