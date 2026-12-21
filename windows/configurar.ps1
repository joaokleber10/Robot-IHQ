# Roda uma vez pelo instalador (.exe), como administrador: prepara a pasta de dados, o .env e o HTTPS.
# Não mexe num .env que já exista (atualizações mantêm a configuração).
param(
    [string]$Admins = "",
    [ValidateSet("simulacao", "real")][string]$Modo = "simulacao",
    [string]$Usuario = "",
    [switch]$Rede
)
. "$PSScriptRoot\comum.ps1"
if (-not $Instalado) { throw "configurar.ps1 é só para a instalação pelo .exe." }
New-Item -ItemType Directory -Force $PastaDados, $Dados, $Logs | Out-Null
Start-Transcript -Path (Join-Path $Logs "configurar.log") -Force | Out-Null

if (-not (Test-Path $EnvArquivo)) {
    $segredo = & $Python -c "import secrets;print(secrets.token_urlsafe(48))"
    $SenhaAdmin = & $Python -c "import secrets;print(secrets.token_urlsafe(12))"
    $admins = ($Admins -split '[,;\s]+' | Where-Object { $_ }) -join ","
    $linhas = (Get-Content (Join-Path $Raiz ".env.exemplo") -Encoding UTF8) `
        -replace '^SESSION_SECRET=.*$', "SESSION_SECRET=$segredo" `
        -replace '^ADMIN_SENHA_INICIAL=.*$', "ADMIN_SENHA_INICIAL=$SenhaAdmin" `
        -replace '^ADMINS_APLIS=.*$', "ADMINS_APLIS=$admins" `
        -replace '^ROBO_MODO=.*$', "ROBO_MODO=$Modo" `
        -replace '^CORS_ORIGINS=.*$', "CORS_ORIGINS=https://localhost:$Porta"
    # UTF-8 sem BOM (o python-dotenv leria o BOM como parte do primeiro nome)
    [IO.File]::WriteAllLines($EnvArquivo, [string[]]$linhas, (New-Object Text.UTF8Encoding $false))
    # O instalador mostra esta senha na última tela e apaga o arquivo em seguida
    Set-Content (Join-Path $PastaDados "senha-admin-inicial.txt") $SenhaAdmin -Encoding ASCII -NoNewline
}

# Certificado HTTPS do painel; confiado neste PC para o navegador não reclamar em https://localhost
Garantir-Certificado
$crt = Join-Path $Tls "painel.crt"
$cert = New-Object Security.Cryptography.X509Certificates.X509Certificate2 $crt
$loja = Abrir-RaizMaquina
try {
    if (-not ($loja.Certificates | Where-Object Thumbprint -eq $cert.Thumbprint)) { $loja.Add($cert) }
} finally { $loja.Close() }

# Só o administrador do PC e o usuário que roda o robô leem os dados (há dados de paciente e o segredo da sessão)
if ($Usuario) {
    # Permissões só na pasta raiz; tudo dentro dela volta a herdar dela (as marcas de herança não valem em arquivos)
    & icacls $PastaDados /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" "${Usuario}:(OI)(CI)M" /Q | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Não consegui ajustar as permissões de $PastaDados para $Usuario." }
    & icacls (Join-Path $PastaDados "*") /reset /T /C /Q | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Não consegui aplicar as permissões dentro de $PastaDados." }
}

Remove-NetFirewallRule -DisplayName "Robo IHQ - painel" -ErrorAction SilentlyContinue
if ($Rede) {
    New-NetFirewallRule -DisplayName "Robo IHQ - painel" -Direction Inbound -Protocol TCP -LocalPort $Porta `
        -Action Allow -Profile Private | Out-Null
}
Write-Host "Robô IHQ configurado. Dados em $PastaDados"
Stop-Transcript | Out-Null
