# Atalho "Robô IHQ": liga o robô se ele estiver desligado e abre o painel no navegador.
# -SemNavegador: só liga (usado ao entrar no Windows).
param([switch]$SemNavegador)
. "$PSScriptRoot\comum.ps1"
try {
    if (-not (Testar-Api)) { & "$PSScriptRoot\iniciar.ps1" | Out-Null }
    if (-not $SemNavegador) { Start-Process "https://localhost:$Porta" }
} catch {
    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show("Não consegui ligar o Robô IHQ.`n`n$($_.Exception.Message)`n`nLogs em: $Logs",
        "Robô IHQ", "OK", "Error") | Out-Null
    exit 1
}
