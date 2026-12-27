param([string]$OutputName = 'Soundtrack.exe')
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$app = Split-Path -Parent $here
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path $csc)) { throw "未找到 csc.exe：$csc" }
Push-Location $here
try {
    & $csc /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 /win32icon:"$app\static\soundtrack.ico" /out:"$OutputName" /r:System.Windows.Forms.dll "SoundtrackLauncher.cs"
    if ($LASTEXITCODE -ne 0) { throw "编译失败 (exit $LASTEXITCODE)" }
    Get-Item (Join-Path $here $OutputName) | Select-Object Name, Length, LastWriteTime | Format-Table -AutoSize
} finally {
    Pop-Location
}
