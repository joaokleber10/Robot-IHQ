# Prepara este computador para o Robô IHQ, de ponta a ponta. Pode rodar de novo para atualizar.
# Se faltar Python 3.12+ ou Node.js 20+, instala pelo winget (pode pedir confirmação do Windows).
# -SemPerguntas: responde "não" a tudo (modo simulação, sem atalhos extras) — usado no teste automático.
# -Atualizacao: usado pelo "Atualizar Robo IHQ.bat"; mantém .env, certificado e atalhos como estão, sem perguntas.
param([switch]$SemPerguntas, [switch]$Atualizacao)
. "$PSScriptRoot\comum.ps1"

function Passo($texto) { Write-Host "`n== $texto ==" -ForegroundColor Cyan }
function Perguntar($texto, $padrao = "S") {
    if ($SemPerguntas) { return $false }
    $r = Read-Host "$texto (S/N) [$padrao]"
    if (-not $r) { $r = $padrao }
    return $r -match '^[sSyY]'
}
function Atualizar-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}
# Acha um Python 3.12+ que funcione (o "python" da Microsoft Store é só um atalho que não roda nada)
function Achar-Python {
    foreach ($c in "py -3", "python") {
        $partes = $c -split ' '
        if (-not (Get-Command $partes[0] -ErrorAction SilentlyContinue)) { continue }
        $resto = @($partes | Select-Object -Skip 1)
        $v = & $partes[0] @resto -c "import sys;print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -eq 0 -and $v -and [version]"$v" -ge [version]"3.12") { return $c }
    }
    return $null
}
function Instalar-Com-Winget($id, $nome) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "Falta o $nome e este Windows não tem o winget. Instale o $nome à mão e rode de novo."
    }
    Write-Host "Instalando $nome pelo winget..."
    winget install --id $id -e --silent --accept-package-agreements --accept-source-agreements
    Atualizar-Path
}

Write-Host "== Robô IHQ: preparando este computador ==" -ForegroundColor Cyan

Passo "Python"
$py = Achar-Python
if (-not $py) { Instalar-Com-Winget "Python.Python.3.13" "Python 3.13"; $py = Achar-Python }
if (-not $py) { throw "O Python foi instalado mas ainda não aparece. Feche esta janela e rode o Instalar.bat de novo." }
$pyPartes = $py -split ' '
$pyArgs = @($pyPartes | Select-Object -Skip 1)
Write-Host "Usando: $py"

Passo "Node.js (só para montar o painel)"
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { Instalar-Com-Winget "OpenJS.NodeJS.LTS" "Node.js LTS" }
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw "O Node.js foi instalado mas ainda não aparece. Feche esta janela e rode o Instalar.bat de novo." }

Passo "Ambiente do robô"
if (-not (Test-Path $Python)) { & $pyPartes[0] @pyArgs -m venv $Venv; if ($LASTEXITCODE -ne 0) { throw "Não consegui criar o ambiente do Python." } }
& $Python -m pip install --upgrade pip --quiet --disable-pip-version-check
& $Python -m pip install -r (Join-Path $Backend "requirements.txt") --disable-pip-version-check
if ($LASTEXITCODE -ne 0) { throw "Falhou a instalação das dependências do Python." }
Write-Host "Instalando o navegador do robô (Chromium)..."
& $Python -m playwright install chromium
if ($LASTEXITCODE -ne 0) { throw "Falhou a instalação do navegador do robô." }

Passo "Painel"
Push-Location $Frontend
try {
    npm ci; if ($LASTEXITCODE -ne 0) { throw "npm ci falhou." }
    npm run build; if ($LASTEXITCODE -ne 0) { throw "A montagem do painel falhou." }
} finally { Pop-Location }

Passo "Configuração (.env)"
New-Item -ItemType Directory -Force $Dados, $Logs | Out-Null
function Ler-SenhaAdmin {
    while ($true) {
        $s1 = Read-Host "Senha do administrador do painel (mínimo 8 caracteres; Enter = gerar uma)" -AsSecureString
        $t1 = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s1))
        if (-not $t1) { return $null }
        if ($t1.Length -lt 8) { Write-Host "A senha precisa ter pelo menos 8 caracteres." -ForegroundColor Red; continue }
        if ($t1 -match '[''\\\r\n]|\$\{') { Write-Host "A senha não pode ter aspas simples ('), barra invertida (\) nem `${." -ForegroundColor Red; continue }
        $s2 = Read-Host "Repita a senha" -AsSecureString
        $t2 = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s2))
        if ($t1 -ceq $t2) { return $t1 }
        Write-Host "As senhas não conferem. Tente de novo." -ForegroundColor Red
    }
}
if (-not (Test-Path $EnvArquivo)) {
    $segredo = & $Python -c "import secrets;print(secrets.token_urlsafe(48))"
    $nomeAdmin = "admin"
    $senhaAdmin = $null
    $admins = ""
    if (-not $SemPerguntas) {
        $n = Read-Host "Nome do usuário administrador do painel [admin]"
        if ($n -and $n.Trim()) { $nomeAdmin = $n.Trim() -replace '[^\w.@-]', '' }
        $senhaAdmin = Ler-SenhaAdmin
        $admins = Read-Host "Usuários do apLIS que também serão ADMINISTRADORES do painel (separe por vírgula; Enter = nenhum)"
        $admins = ($admins -split '[,;\s]+' | Where-Object { $_ }) -join ","
    }
    $gerada = -not $senhaAdmin
    if ($gerada) { $senhaAdmin = & $Python -c "import secrets;print(secrets.token_urlsafe(12))" }
    $modo = if (Perguntar "O robô deve operar o apLIS de verdade? (N = só simulação, para treinar)" "N") { "real" } else { "simulacao" }
    # Troca linha a linha sem -replace (uma senha com $ estragaria a troca). Valores entre aspas simples: o .env lê literal.
    $valores = @{ SESSION_SECRET = $segredo; ADMIN_USUARIO = $nomeAdmin; ADMIN_SENHA_INICIAL = "'$senhaAdmin'";
                  ADMINS_APLIS = $admins; ROBO_MODO = $modo }
    $linhas = foreach ($l in (Get-Content (Join-Path $Raiz ".env.exemplo") -Encoding UTF8)) {
        $chave = ($l -split '=', 2)[0]
        if ($l -notmatch '^\s*#' -and $valores.ContainsKey($chave)) { "$chave=$($valores[$chave])" } else { $l }
    }
    [IO.File]::WriteAllLines($EnvArquivo, [string[]]$linhas, (New-Object Text.UTF8Encoding $false))
    if ($gerada) {
        Write-Host "Administrador do painel: usuário '$nomeAdmin', senha $senhaAdmin  (anote; ela fica no .env)" -ForegroundColor Yellow
    } else {
        Write-Host "Administrador do painel: usuário '$nomeAdmin' com a senha que você escolheu." -ForegroundColor Yellow
    }
} else {
    Write-Host "O .env já existe e foi mantido (o administrador do painel não muda)."
}

Passo "Certificado HTTPS do painel"
Garantir-Certificado
$cert = New-Object Security.Cryptography.X509Certificates.X509Certificate2 (Join-Path $Tls "painel.crt")
$loja = New-Object Security.Cryptography.X509Certificates.X509Store "Root", "CurrentUser"
$loja.Open("ReadWrite")
try {
    if (-not $Atualizacao -and -not ($loja.Certificates | Where-Object Thumbprint -eq $cert.Thumbprint)) {
        if (Perguntar "Confiar no certificado do painel neste usuário? (tira o aviso do navegador; o Windows vai pedir confirmação)" "S") {
            $loja.Add($cert)
        }
    }
} finally { $loja.Close() }

Passo "Atalhos"
$ps = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
$icone = Join-Path $PSScriptRoot "robo-ihq.ico"
$shell = New-Object -ComObject WScript.Shell
function Criar-Atalho($arquivo, $script, $extra = "") {
    $a = $shell.CreateShortcut($arquivo)
    $a.TargetPath = $ps
    $a.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$(Join-Path $PSScriptRoot $script)`" $extra"
    $a.WorkingDirectory = $PSScriptRoot
    $a.IconLocation = $icone
    $a.Save()
}
$menu = Join-Path ([Environment]::GetFolderPath("Programs")) "Robô IHQ"
New-Item -ItemType Directory -Force $menu | Out-Null
Criar-Atalho (Join-Path $menu "Robô IHQ.lnk") "abrir.ps1"
Criar-Atalho (Join-Path $menu "Parar o Robô IHQ.lnk") "parar.ps1"
if (-not $Atualizacao -and (Perguntar "Criar atalho na Área de Trabalho?" "S")) {
    Criar-Atalho (Join-Path ([Environment]::GetFolderPath("Desktop")) "Robô IHQ.lnk") "abrir.ps1"
}
$inicio = Join-Path ([Environment]::GetFolderPath("Startup")) "Robô IHQ.lnk"
if (-not $Atualizacao -and (Perguntar "Ligar o robô sozinho quando $env:USERNAME entrar no Windows?" "S")) {
    Criar-Atalho $inicio "abrir.ps1" "-SemNavegador"
}

Write-Host "`nPronto! Use o atalho 'Robô IHQ' no menu Iniciar para ligar o robô e abrir o painel (https://localhost:$Porta)." -ForegroundColor Green
Write-Host "Para liberar o painel para outros PCs da rede: rode windows\liberar-na-rede.ps1 como administrador."
