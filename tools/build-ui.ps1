$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
New-Item -ItemType Directory -Force -Path (Join-Path $root ".work") | Out-Null
$env:TEMP = Join-Path $root ".work"
$env:TMP = $env:TEMP
$build = Join-Path $env:TEMP "ui-build"
New-Item -ItemType Directory -Force -Path $build | Out-Null
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vs) { throw "Visual Studio C++ build tools are required." }
& (Join-Path $vs "Common7\Tools\Launch-VsDevShell.ps1") -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
Set-Location -LiteralPath $root
$dll = Join-Path $build 'tiivoo_ui.dll'
& cl.exe /nologo /std:c11 /W4 /WX /O2 /MT /LD /utf-8 /Fo"$build\ui.obj" /Fe"$dll" studio\ui.c /link /IMPLIB:"$build\ui.lib"
if ($LASTEXITCODE) { throw "UI compilation failed." }
