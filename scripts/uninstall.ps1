$ErrorActionPreference = "Stop"

$AppDir = Join-Path $env:LOCALAPPDATA "zavox"
$StartupDir = [Environment]::GetFolderPath("Startup")
$ShortcutPath = Join-Path $StartupDir "Zavox.lnk"

Get-Process -Name "zavox-daemon" -ErrorAction SilentlyContinue | Stop-Process -Force

if (Test-Path $ShortcutPath) {
    Remove-Item -Force $ShortcutPath
}

if (Test-Path $AppDir) {
    Remove-Item -Recurse -Force $AppDir
}

Write-Host "==> Uninstalled Zavox. (User config at $env:APPDATA\zavox preserved.)"
