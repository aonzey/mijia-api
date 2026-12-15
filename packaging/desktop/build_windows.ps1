#requires -Version 5.1
# Windows 打包：PyInstaller 单文件 + 便携 ZIP + NSIS 安装包（如已安装 makensis）
param(
    [switch] $SkipInstaller,
    [string] $Python = "python"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSCommandPath))
$OutDir = Join-Path $Root "dist\windows"
$Spec = Join-Path $Root "packaging\pyinstaller\mijia-api-app.spec"

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

Write-Host "[1/5] 准备 Python 依赖..."
& $Python -m pip install -q -r (Join-Path $Root "requirements.txt") pyinstaller
if ($LASTEXITCODE -ne 0) { throw "依赖安装失败" }

Write-Host "[2/5] PyInstaller 构建..."
Push-Location $Root
try {
    & $Python -m PyInstaller --noconfirm --clean --distpath $OutDir --workpath (Join-Path $Root "build\windows") $Spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller 构建失败" }
} finally {
    Pop-Location
}

$Exe = Join-Path $OutDir "mijia-api-app.exe"
if (-not (Test-Path $Exe)) { throw "未找到 $Exe" }

Write-Host "[3/5] 复制许可与说明..."
Copy-Item (Join-Path $Root "NOTICE.md") -Destination $OutDir -Force
Copy-Item (Join-Path $Root "LICENSE.upstream") -Destination $OutDir -Force

Write-Host "[4/5] 生成便携包..."
$Zip = Join-Path $OutDir "MijiaApiApp-windows-portable.zip"
if (Test-Path $Zip) { Remove-Item $Zip -Force }
Compress-Archive -Path (Join-Path $OutDir "*") -DestinationPath $Zip

if (-not $SkipInstaller -and (Get-Command makensis -ErrorAction SilentlyContinue)) {
    Write-Host "[5/5] 生成 NSIS 安装包..."
    & makensis "/DPRODUCT_VERSION=1.0.0" "/DSOURCE_DIR=$OutDir" (Join-Path $Root "packaging\desktop\windows\installer.nsi")
} else {
    Write-Host "[5/5] 跳过 NSIS（未安装 makensis 或指定了 -SkipInstaller）"
}

Write-Host "完成：$OutDir"
Get-ChildItem $OutDir | Select-Object Name, Length
