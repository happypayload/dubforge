# Builds "DubForge Setup.exe" (one file to send to a friend) into ..\..\dist.
# Packs the app files into a zip, embeds it, compiles Setup.cs with the C#
# compiler that ships with Windows (.NET Framework 4.5+).
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$app = Split-Path -Parent $here
$dist = Join-Path (Split-Path -Parent $app) 'dist'
$files = @('DubForge.exe', 'dubforge.py', 'dubforge_app.py', 'models.py', 'README.md',
           'DubForge.bat', 'DubForge App.bat', 'DubForge Start.bat', 'DubForge.ps1',
           'ui\index.html', 'ui\app.css', 'ui\app.js', 'ui\i18n.js', 'ui\icon.ico', 'ui\icon.png')
# every translation file in ui\lang
$files += Get-ChildItem (Join-Path $app 'ui\lang') -Filter *.json | ForEach-Object { 'ui\lang\' + $_.Name }

$stage = Join-Path ([IO.Path]::GetTempPath()) ('dubforge_setup_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force (Join-Path $stage 'payload\ui\lang') | Out-Null
try {
    foreach ($f in $files) { Copy-Item (Join-Path $app $f) (Join-Path $stage "payload\$f") }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = Join-Path $stage 'payload.zip'
    [IO.Compression.ZipFile]::CreateFromDirectory((Join-Path $stage 'payload'), $zip, 'Optimal', $false)

    $csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    if (-not (Test-Path $csc)) { $csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe' }
    New-Item -ItemType Directory -Force $dist | Out-Null
    $out = Join-Path $dist 'DubForge Setup.exe'
    & $csc /nologo /target:winexe /optimize+ /codepage:65001 "/win32icon:$(Join-Path $app 'ui\icon.ico')" `
        /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll `
        "/resource:$zip,payload.zip" "/out:$out" (Join-Path $here 'Setup.cs')
    if ($LASTEXITCODE -ne 0) { throw "csc failed ($LASTEXITCODE)" }
    $size = [math]::Round((Get-Item $out).Length / 1KB)
    "Built $out ($size KB)"
} finally {
    Remove-Item -Recurse -Force $stage
}
