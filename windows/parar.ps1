# Desliga a API e o robô que o iniciar.ps1 ligou (só esses processos).
param([switch]$Silencioso)
. "$PSScriptRoot\comum.ps1"
if (Test-Path $Pids) {
    $p = Get-Content $Pids -Raw | ConvertFrom-Json
    foreach ($id in @($p.robo, $p.api)) {
        if ($id) { Stop-Process -Id $id -Force -ErrorAction SilentlyContinue }
    }
    Remove-Item $Pids -Force
    if (-not $Silencioso) { Write-Host "Robô IHQ desligado." -ForegroundColor Yellow }
} elseif (-not $Silencioso) {
    Write-Host "O Robô IHQ não estava ligado por estes scripts."
}
