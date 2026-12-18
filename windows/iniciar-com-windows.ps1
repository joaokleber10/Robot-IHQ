# Faz o Robô IHQ ligar sozinho quando este usuário entra no Windows (o navegador do robô aparece nesta sessão).
# Para desfazer: Unregister-ScheduledTask -TaskName "Robo IHQ" -Confirm:$false
. "$PSScriptRoot\comum.ps1"
$acao = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$PSScriptRoot\iniciar.ps1`""
$gatilho = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$cfg = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit 0
Register-ScheduledTask -TaskName "Robo IHQ" -Action $acao -Trigger $gatilho -Settings $cfg -Force | Out-Null
Write-Host "Pronto: o Robô IHQ vai ligar sozinho quando $env:USERNAME entrar no Windows." -ForegroundColor Green
