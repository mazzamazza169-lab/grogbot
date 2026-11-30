$ErrorActionPreference = 'Stop'
$Root = 'D:\grogbot'
$Scripts = Join-Path $Root 'scripts'
New-Item -ItemType Directory -Force -Path $Scripts | Out-Null
$pull = Join-Path $Scripts 'pull.ps1'
Invoke-WebRequest 'https://raw.githubusercontent.com/mazzamazza169-lab/grogbot/main/scripts/pull.ps1' -OutFile $pull -UseBasicParsing
schtasks /Create /TN 'grogbot-deploy' /SC MINUTE /MO 15 /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -File D:\grogbot\scripts\pull.ps1" /F
Write-Output 'Zadanie grogbot-deploy sozdano, kazhdye 15 minut'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File $pull
