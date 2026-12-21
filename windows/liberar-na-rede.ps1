# Libera a porta do painel no Firewall do Windows SÓ para redes privadas (rede do laboratório).
# Rode como administrador. Para desfazer: Remove-NetFirewallRule -DisplayName "Robo IHQ - painel"
. "$PSScriptRoot\comum.ps1"
New-NetFirewallRule -DisplayName "Robo IHQ - painel" -Direction Inbound -Protocol TCP -LocalPort $Porta `
    -Action Allow -Profile Private | Out-Null
Write-Host "Porta $Porta liberada na rede privada. Nos outros PCs: https://$env:COMPUTERNAME`:$Porta" -ForegroundColor Green
