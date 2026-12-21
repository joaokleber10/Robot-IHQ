# Liga a API (que também serve o painel) e o robô, em segundo plano. O .env da raiz é lido pelo programa.
. "$PSScriptRoot\comum.ps1"
& "$PSScriptRoot\parar.ps1" -Silencioso
New-Item -ItemType Directory -Force $Dados, $Logs | Out-Null
if (-not (Test-Path (Join-Path $Frontend "dist\index.html"))) { throw "O painel não foi gerado. Rode 'Instalar.bat' antes." }

# HTTPS: a senha do apLIS digitada no login não passa aberta pela rede. O cookie de sessão só vai por HTTPS.
Garantir-Certificado
$env:COOKIE_SEGURO = "1"
$apiArgs = "-m uvicorn app.main:app --host 0.0.0.0 --port $Porta " +
    "--ssl-certfile `"$(Join-Path $Tls 'painel.crt')`" --ssl-keyfile `"$(Join-Path $Tls 'painel.key')`""

$api = Start-Process -FilePath $Python -WorkingDirectory $Backend -WindowStyle Hidden -PassThru `
    -ArgumentList $apiArgs `
    -RedirectStandardOutput (Join-Path $Logs "api.out.log") -RedirectStandardError (Join-Path $Logs "api.log")
Start-Sleep -Seconds 3
$robo = Start-Process -FilePath $Python -WorkingDirectory $Backend -WindowStyle Hidden -PassThru `
    -ArgumentList "-m", "robo" `
    -RedirectStandardOutput (Join-Path $Logs "robo.out.log") -RedirectStandardError (Join-Path $Logs "robo.log")
@{ api = $api.Id; robo = $robo.Id } | ConvertTo-Json | Set-Content $Pids -Encoding UTF8

# Conferência local da API: aceita o certificado próprio do painel só nesta chamada.
$extra = @{}
if ($PSVersionTable.PSVersion.Major -ge 6) { $extra.SkipCertificateCheck = $true }
else {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    [Net.ServicePointManager]::ServerCertificateValidationCallback = { $true }
}
$ok = $false
foreach ($i in 1..20) {
    try { $h = Invoke-RestMethod "https://127.0.0.1:$Porta/api/v1/health" -TimeoutSec 2 @extra; $ok = $true; break } catch { Start-Sleep 1 }
}
if (-not $ok) { throw "A API não respondeu. Veja $Logs\api.log" }
Write-Host "Robô IHQ ligado: modo $($h.modo). Painel: https://localhost:$Porta (na rede: https://$env:COMPUTERNAME`:$Porta)" -ForegroundColor Green
