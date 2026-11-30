# Builds build/AI Presentation Coach.exe from launcher_stub.cs using the .NET
# Framework compiler that ships with Windows (no downloads).
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path $csc)) {
    Write-Host "csc.exe not found at the expected .NET Framework location. Use a standard Windows install (.NET Framework 4.x) to build the launcher."
    exit 1
}
$out = Join-Path $here 'build'
New-Item -ItemType Directory -Force $out | Out-Null
$exe = Join-Path $out 'AI Presentation Coach.exe'
& $csc /nologo /target:winexe /optimize+ /r:System.Windows.Forms.dll "/out:$exe" (Join-Path $here 'launcher_stub.cs')
if ($LASTEXITCODE -ne 0) {
    Write-Host "csc.exe failed (exit $LASTEXITCODE)."
    exit $LASTEXITCODE
}
Write-Host "Built: $exe"
