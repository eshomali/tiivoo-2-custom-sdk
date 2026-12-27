$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$dest = Join-Path $root ".work"
New-Item -ItemType Directory -Force -Path $dest | Out-Null
$csc = Join-Path $env:SystemRoot "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& $csc /nologo /target:winexe /platform:x64 /optimize+ /warnaserror+ /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /win32icon:studio\studio.ico "/out:$dest\Tiivoo Studio.exe" tools\Launcher.cs
if ($LASTEXITCODE) { throw "Launcher compilation failed." }
