# 编译原生桌面宿主 SoundtrackHost.exe（使用 Windows 自带的 .NET Framework csc.exe，无需 Visual Studio）
# 用法：powershell -ExecutionPolicy Bypass -File build.ps1
param([string]$OutputName = 'SoundtrackHost.exe')
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path $csc)) { throw "未找到 csc.exe：$csc" }
Push-Location -LiteralPath $here
try {
    & $csc /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 `
        /win32icon:"..\static\soundtrack.ico" `
        /resource:..\static\soundtrack.ico,aurora.ico `
        /resource:..\static\soundtrack-noir.ico,noir.ico `
        /resource:..\static\soundtrack-ivory.ico,ivory.ico `
        /resource:..\static\soundtrack-ocean.ico,ocean.ico `
        /resource:..\static\soundtrack-forest.ico,forest.ico `
        /resource:..\static\soundtrack-sunset.ico,sunset.ico `
        /out:"$OutputName" `
        /r:System.Windows.Forms.dll /r:System.Drawing.dll `
        /r:"Microsoft.Web.WebView2.Core.dll" /r:"Microsoft.Web.WebView2.WinForms.dll" `
        "SoundtrackHost.cs" "AudioSessions.cs" "DesktopGlass.cs"
    if ($LASTEXITCODE -ne 0) { throw "编译失败 (exit $LASTEXITCODE)" }
    Get-Item "$here\$OutputName" | Select-Object Name, Length, LastWriteTime | Format-Table -AutoSize
} finally {
    Pop-Location
}
