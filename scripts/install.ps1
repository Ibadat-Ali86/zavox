$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$AppDir = Join-Path $env:LOCALAPPDATA "zavox"
$ConfigDir = Join-Path $env:APPDATA "zavox"

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Error "uv is required. Install it from https://docs.astral.sh/uv/getting-started/installation/"
    exit 1
}

Write-Host "==> Installing Zavox into $AppDir"
New-Item -ItemType Directory -Force -Path $AppDir | Out-Null
New-Item -ItemType Directory -Force -Path $ConfigDir | Out-Null

Copy-Item -Force (Join-Path $RepoRoot "pyproject.toml") $AppDir
Copy-Item -Force (Join-Path $RepoRoot ".python-version") $AppDir
Copy-Item -Force (Join-Path $RepoRoot "README.md") $AppDir
if (Test-Path (Join-Path $RepoRoot "uv.lock")) {
    Copy-Item -Force (Join-Path $RepoRoot "uv.lock") $AppDir
}

$DaemonDst = Join-Path $AppDir "daemon"
if (Test-Path $DaemonDst) {
    Remove-Item -Recurse -Force $DaemonDst
}
Copy-Item -Recurse (Join-Path $RepoRoot "daemon") $DaemonDst

Push-Location $AppDir
try {
    uv sync --no-dev
} finally {
    Pop-Location
}

$Launcher = Join-Path $AppDir "start-zavox.vbs"
$Exe = Join-Path $AppDir ".venv\Scripts\zavox-daemon.exe"
@"
Set WshShell = CreateObject("WScript.Shell")
WshShell.Run """$Exe"" --prewarm", 0, False
"@ | Set-Content -Encoding ASCII $Launcher

$StartupDir = [Environment]::GetFolderPath("Startup")
$ShortcutPath = Join-Path $StartupDir "Zavox.lnk"
$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = "wscript.exe"
$Shortcut.Arguments = "`"$Launcher`""
$Shortcut.WorkingDirectory = $AppDir
$Shortcut.Save()

Write-Host "==> Starting Zavox in the system tray"
Start-Process -FilePath "wscript.exe" -ArgumentList "`"$Launcher`""

Write-Host "==> Done! Hold Right Alt to dictate, release to translate & paste."
Write-Host "    Config file: $ConfigDir\config.json"
