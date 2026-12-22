<#
Builds the release zip: dist\<name>-<version>-windows.zip

Usage:
    .\build.ps1 [-Ffmpeg C:\path\ffmpeg.exe]

Name and version come from videmere\__init__.py. Without -Ffmpeg the ffmpeg on PATH is used;
it needs libsvtav1, libopus and libx264 (the gyan.dev "full" build has them, "essentials" does not).
#>
param(
    [string]$Ffmpeg = ""
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$init = Get-Content videmere\__init__.py -Raw
$Name = [regex]::Match($init, 'APP_NAME = "([^"]+)"').Groups[1].Value
$Version = [regex]::Match($init, '__version__ = "([^"]+)"').Groups[1].Value
$parts = [regex]::Match($Version, '^(\d+)\.(\d+)(?:\.(\d+))?$')
if (-not $Name -or -not $parts.Success) { throw "Cannot read name and version from videmere\__init__.py" }
$fix = if ($parts.Groups[3].Success) { $parts.Groups[3].Value } else { "0" }
$numbers = "$($parts.Groups[1].Value), $($parts.Groups[2].Value), $fix, 0"

$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) { python -m venv .venv }
& $python -m pip install -q --disable-pip-version-check -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
& $python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }

if (-not $Ffmpeg) { $Ffmpeg = (Get-Command ffmpeg -ErrorAction Stop).Source }
$encoders = & $Ffmpeg -hide_banner -encoders 2>$null | Out-String
foreach ($encoder in "libsvtav1", "libopus", "libx264") {
    if ($encoders -notmatch $encoder) { throw "$Ffmpeg has no $encoder" }
}
$ffmpegLicense = Join-Path (Split-Path (Split-Path $Ffmpeg)) "LICENSE"
if (-not (Test-Path $ffmpegLicense)) { throw "ffmpeg license not found: $ffmpegLicense" }

Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force build | Out-Null
@"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($numbers), prodvers=($numbers), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('ProductName', '$Name'),
      StringStruct('FileDescription', '$Name'),
      StringStruct('FileVersion', '$Version'),
      StringStruct('ProductVersion', '$Version'),
      StringStruct('OriginalFilename', '$Name.exe'),
      StringStruct('LegalCopyright', 'GPL-3.0')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@ | Set-Content build\version.txt -Encoding ascii

# PyInstaller logs to stderr; when output is redirected, Windows PowerShell would take that as an error.
$ErrorActionPreference = "Continue"
& $python -m PyInstaller --noconfirm --clean --windowed --onedir `
    --name $Name --icon "$PSScriptRoot\assets\icon.ico" --version-file "$PSScriptRoot\build\version.txt" `
    --add-data "$PSScriptRoot\assets\icon.ico;assets" `
    --add-data "$PSScriptRoot\assets\fonts;assets\fonts" `
    --collect-all tkinterdnd2 `
    --specpath build `
    run.py
$ErrorActionPreference = "Stop"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

$app = "dist\$Name"
New-Item -ItemType Directory -Force "$app\_internal\ffmpeg" | Out-Null
Copy-Item $Ffmpeg "$app\_internal\ffmpeg\ffmpeg.exe"
Copy-Item $ffmpegLicense "$app\_internal\ffmpeg\LICENSE.txt"
Copy-Item LICENSE "$app\LICENSE.txt"

$zip = "dist\$($Name.ToLower())-$Version-windows.zip"
Compress-Archive -Path $app -DestinationPath $zip -CompressionLevel Optimal
$size = [math]::Round((Get-Item $zip).Length / 1MB, 1)
Write-Host "Done: $zip ($size MB)"
Write-Host "SHA256: $((Get-FileHash $zip -Algorithm SHA256).Hash)"
