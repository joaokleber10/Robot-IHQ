# Instala o Robô IHQ neste computador (Windows). Pode rodar de novo para atualizar dependências.
# Precisa de: Python 3.12+ e Node.js 20+ instalados (python e npm no PATH).
. "$PSScriptRoot\comum.ps1"
if ($Instalado) { throw "Este Robô IHQ veio do instalador (.exe). Para atualizar, rode o instalador da versão nova." }

Write-Host "== Robô IHQ: instalação ==" -ForegroundColor Cyan
foreach ($cmd in "python", "npm") {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { throw "Não achei '$cmd'. Instale o Python 3.12+ e o Node.js 20+ e rode de novo." }
}

if (-not (Test-Path $Python)) {
    Write-Host "Criando o ambiente do Python..."
    python -m venv $Venv
}
& $Python -m pip install --upgrade pip --quiet
& $Python -m pip install -r (Join-Path $Backend "requirements.txt")
Write-Host "Instalando o navegador do robô (Chromium)..."
& $Python -m playwright install chromium

Write-Host "Gerando o painel..."
Push-Location $Frontend
try { npm ci; npm run build } finally { Pop-Location }

$Env = $EnvArquivo
if (-not (Test-Path $Env)) {
    Write-Host "Criando o .env a partir do .env.exemplo..."
    $segredo = & $Python -c "import secrets;print(secrets.token_urlsafe(48))"
    $senhaAdmin = & $Python -c "import secrets;print(secrets.token_urlsafe(12))"
    (Get-Content (Join-Path $Raiz ".env.exemplo") -Encoding UTF8) `
        -replace '^SESSION_SECRET=.*$', "SESSION_SECRET=$segredo" `
        -replace '^ADMIN_SENHA_INICIAL=.*$', "ADMIN_SENHA_INICIAL=$senhaAdmin" |
        Set-Content $Env -Encoding UTF8
    Write-Host "Senha inicial do usuário admin do painel: $senhaAdmin  (anote; ela fica no .env)" -ForegroundColor Yellow
}
New-Item -ItemType Directory -Force $Dados, $Logs | Out-Null
Write-Host "Criando o certificado HTTPS do painel..."
Garantir-Certificado
Write-Host "Pronto. Revise o .env (ROBO_MODO=real para operar o apLIS) e rode 'Iniciar Robo IHQ.bat'." -ForegroundColor Green
