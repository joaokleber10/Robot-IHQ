# Atualiza o Robô IHQ instalado neste computador com a versão desta pasta (a versão nova, descompactada).
# Mantém o .env, os dados (backend\dados), os logs e o perfil do navegador. Usado pelo "Atualizar Robo IHQ.bat".
# -Destino: pasta da instalação (sem ela, acha pelo atalho "Robô IHQ" do menu Iniciar ou pergunta).
param([string]$Destino)
$ErrorActionPreference = "Stop"
$Novo = Split-Path -Parent $PSScriptRoot

function E-Instalacao($pasta) { $pasta -and (Test-Path (Join-Path $pasta "backend\app")) -and (Test-Path (Join-Path $pasta "windows\comum.ps1")) }
function Achar-Instalacao {
    $atalho = Join-Path ([Environment]::GetFolderPath("Programs")) "Robô IHQ\Robô IHQ.lnk"
    if (Test-Path $atalho) {
        $dir = (New-Object -ComObject WScript.Shell).CreateShortcut($atalho).WorkingDirectory
        if ($dir) { $p = Split-Path -Parent $dir; if (E-Instalacao $p) { return $p } }
    }
    foreach ($p in "C:\Robot-IHQ", (Join-Path $env:USERPROFILE "Robot-IHQ")) { if ((E-Instalacao $p) -and (Test-Path (Join-Path $p ".env"))) { return $p } }
    Add-Type -AssemblyName System.Windows.Forms
    $d = New-Object System.Windows.Forms.FolderBrowserDialog
    $d.Description = "Não achei o Robô IHQ instalado. Escolha a pasta onde ele está (a que tem o arquivo .env)."
    if ($d.ShowDialog() -eq "OK" -and (E-Instalacao $d.SelectedPath)) { return $d.SelectedPath }
    throw "Não achei a instalação do Robô IHQ. Se ele ainda não foi instalado, use windows\Instalar.bat."
}
function Versao($pasta) {
    try { (Get-Content (Join-Path $pasta "frontend\package.json") -Raw | ConvertFrom-Json).version } catch { "?" }
}

Write-Host "== Robô IHQ: atualização ==" -ForegroundColor Cyan
if (-not (E-Instalacao $Novo)) { throw "Esta pasta não parece uma versão do Robô IHQ. Descompacte o zip inteiro e rode o .bat de dentro dele." }
$Dest = if ($Destino) { $Destino } else { Achar-Instalacao }
if (-not (E-Instalacao $Dest)) { throw "A pasta $Dest não é uma instalação do Robô IHQ." }
$Dest = (Resolve-Path $Dest).Path
$mesmaPasta = $Dest.TrimEnd('\') -ieq (Resolve-Path $Novo).Path.TrimEnd('\')
Write-Host "Instalação: $Dest  (versão $(Versao $Dest) -> $(Versao $Novo))"

Write-Host "`n== Desligando o robô ==" -ForegroundColor Cyan
& (Join-Path $Dest "windows\parar.ps1") -Silencioso

if (-not $mesmaPasta) {
    Write-Host "`n== Copiando a versão nova (o .env e os dados ficam como estão) ==" -ForegroundColor Cyan
    $fora = @(".git", "backend\.venv", "backend\dados", "backend\logs", "backend\perfil_navegador",
              "frontend\node_modules", "frontend\dist") | ForEach-Object { Join-Path $Novo $_ }
    robocopy $Novo $Dest /E /R:2 /W:2 /NFL /NDL /NJH /NJS /NP /XD @fora /XF ".env" | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "A cópia dos arquivos falhou (robocopy $LASTEXITCODE). Feche o painel e tente de novo." }
}

Write-Host "`n== Atualizando dependências e painel ==" -ForegroundColor Cyan
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Dest "windows\instalar.ps1") -Atualizacao
if ($LASTEXITCODE -ne 0) { throw "A preparação da versão nova falhou. Veja as mensagens acima." }

Write-Host "`n== Ligando o robô ==" -ForegroundColor Cyan
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Dest "windows\iniciar.ps1")
if ($LASTEXITCODE -ne 0) { throw "O robô não ligou depois da atualização. Veja os logs em $Dest\backend\logs." }
Write-Host "`nRobô IHQ atualizado para a versão $(Versao $Dest)." -ForegroundColor Green
