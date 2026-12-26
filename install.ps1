$ErrorActionPreference = 'Stop'

$Repo = 'rawh00l/floating-ai'
$AssetName = 'FloatingGeminiAI_Setup.exe'
$DownloadUrl = "https://github.com/$Repo/releases/latest/download/$AssetName"
$TempSetup = Join-Path $env:TEMP $AssetName

Write-Host "Downloading latest Floating AI installer from GitHub..." -ForegroundColor Cyan
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Invoke-WebRequest -Uri $DownloadUrl -OutFile $TempSetup -UseBasicParsing

if (-not (Test-Path $TempSetup)) {
    throw "Failed to download $AssetName"
}

Write-Host "Launching installer..." -ForegroundColor Green
Start-Process -FilePath $TempSetup -Wait
Write-Host "Done! Use Ctrl+Alt+G anytime to toggle Floating AI." -ForegroundColor Green
