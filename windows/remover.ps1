# Roda na desinstalação: desliga o robô e desfaz o que o instalador ligou no Windows.
# Os dados (C:\ProgramData\Robo IHQ) ficam guardados; apague a pasta à mão se não precisar mais deles.
. "$PSScriptRoot\comum.ps1"
$ErrorActionPreference = "Continue"
& "$PSScriptRoot\parar.ps1" -Silencioso
Remove-NetFirewallRule -DisplayName "Robo IHQ - painel" -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName "Robo IHQ" -Confirm:$false -ErrorAction SilentlyContinue
$crt = Join-Path $Tls "painel.crt"
if (Test-Path $crt) {
    $cert = New-Object Security.Cryptography.X509Certificates.X509Certificate2 $crt
    $loja = Abrir-RaizMaquina
    try { $loja.Certificates | Where-Object Thumbprint -eq $cert.Thumbprint | ForEach-Object { $loja.Remove($_) } }
    finally { $loja.Close() }
}
