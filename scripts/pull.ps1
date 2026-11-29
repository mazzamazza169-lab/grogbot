$ErrorActionPreference = 'Stop'
$Root = 'D:\grogbot'
$Url = 'https://github.com/mazzamazza169-lab/grogbot/archive/refs/heads/main.zip'
$Zip = Join-Path $env:TEMP 'grogbot-main.zip'
$Unpack = Join-Path $env:TEMP 'grogbot-unpack'

if (-not (Test-Path $Root)) {
    New-Item -ItemType Directory -Path $Root | Out-Null
}

Invoke-WebRequest -Uri $Url -OutFile $Zip -UseBasicParsing
if (Test-Path $Unpack) { Remove-Item $Unpack -Recurse -Force }
Expand-Archive -LiteralPath $Zip -DestinationPath $Unpack -Force
$Src = Get-ChildItem $Unpack -Directory | Select-Object -First 1

$envFile = Join-Path $Root '.env'
$backup = Join-Path $env:TEMP 'grogbot.env.bak'
if (Test-Path $envFile) { Copy-Item $envFile $backup -Force }

robocopy $Src.FullName $Root /E /NFL /NDL /NJH /NJS /nc /ns /np `
    /XD .git storage logs __pycache__ .github `
    /XF .env .env.bak | Out-Null

if (Test-Path $backup) { Copy-Item $backup $envFile -Force }
Write-Output 'deploy ok'
