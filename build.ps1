param(
    [string]$Version = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

if (-not $Version) {
    $Version = (Get-Content -Raw -LiteralPath (Join-Path $root "VERSION")).Trim()
}
$Version = $Version.Trim().TrimStart("v", "V")
if ($Version -notmatch '^\d+\.\d+\.\d+$') {
    throw "版本号必须形如 1.0.0，当前为：$Version"
}
$parts = $Version.Split(".")
$Version4 = "$Version.0"

$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    throw "未找到 python，请先安装 Python 3.9+ 并加入 PATH。"
}

$nsis = Get-Command makensis -ErrorAction SilentlyContinue
if (-not $nsis) {
    foreach ($candidate in @(
        "C:\Program Files (x86)\NSIS\makensis.exe",
        "C:\Program Files\NSIS\makensis.exe"
    )) {
        if (Test-Path -LiteralPath $candidate) {
            $nsis = Get-Item -LiteralPath $candidate
            break
        }
    }
}
if (-not $nsis) {
    throw "未找到 NSIS 的 makensis.exe，请先安装 NSIS 3.x（winget install --id NSIS.NSIS）。"
}

& $python.Source -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "未安装 PyInstaller，请先执行：python -m pip install -r requirements-dev.txt"
}

Write-Host "==> 清理构建目录"
$buildDir = Join-Path $root "build"
$distDir = Join-Path $root "dist"
$releaseDir = Join-Path $root "release"
foreach ($dir in @($buildDir, $distDir, $releaseDir)) {
    if (Test-Path -LiteralPath $dir) {
        Remove-Item -LiteralPath $dir -Recurse -Force
    }
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
}

Write-Host "==> 生成 Windows 版本信息 (v$Version)"
$templatePath = Join-Path $root "packaging\version_info.template.txt"
$versionInfoPath = Join-Path $buildDir "version_info.txt"
$versionInfo = Get-Content -Raw -LiteralPath $templatePath -Encoding UTF8
$versionInfo = $versionInfo.Replace("@VERSION_MAJOR@", $parts[0])
$versionInfo = $versionInfo.Replace("@VERSION_MINOR@", $parts[1])
$versionInfo = $versionInfo.Replace("@VERSION_PATCH@", $parts[2])
$versionInfo = $versionInfo.Replace("@VERSION4@", $Version4)
$versionInfo = $versionInfo.Replace("@VERSION@", $Version)
Set-Content -LiteralPath $versionInfoPath -Value $versionInfo -Encoding UTF8

Write-Host "==> PyInstaller 打包程序目录"
$iconPath = Join-Path $root "packaging\app.ico"
& $python.Source -m PyInstaller `
    --noconfirm `
    --clean `
    --onedir `
    --windowed `
    --name "KeyMouseRunner" `
    --icon $iconPath `
    --version-file $versionInfoPath `
    --distpath $distDir `
    --workpath (Join-Path $buildDir "pyinstaller") `
    --specpath $buildDir `
    "action_runner.py"
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller 打包失败。"
}
$appDir = Join-Path $distDir "KeyMouseRunner"
$exePath = Join-Path $appDir "KeyMouseRunner.exe"
if (-not (Test-Path -LiteralPath $exePath)) {
    throw "未生成 $exePath"
}

Write-Host "==> NSIS 生成安装包"
& $nsis.FullName "/DVERSION=$Version" "/DVERSION4=$Version4" "packaging\setup.nsi"
if ($LASTEXITCODE -ne 0) {
    throw "NSIS 打包失败。"
}

Write-Host "==> 生成便携压缩包"
$portableRoot = Join-Path $buildDir "portable\KeyMouseRunner"
New-Item -ItemType Directory -Force -Path $portableRoot | Out-Null
Copy-Item -Path (Join-Path $appDir "*") -Destination $portableRoot -Recurse -Force
foreach ($file in @("README.md", "LICENSE", "CHANGELOG.md")) {
    Copy-Item -LiteralPath (Join-Path $root $file) -Destination $portableRoot -Force
}
$zipPath = Join-Path $releaseDir "KeyMouseRunner_v${Version}_windows_x64.zip"
Compress-Archive -LiteralPath (Join-Path $buildDir "portable\KeyMouseRunner") `
    -DestinationPath $zipPath -Force

Write-Host "==> 生成 SHA256SUMS.txt"
$installerPath = Join-Path $releaseDir "KeyMouseRunner_Setup_v${Version}.exe"
$checksumLines = foreach ($file in @($installerPath, $zipPath)) {
    $hash = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()
    "{0}  {1}" -f $hash, (Split-Path -Leaf $file)
}
Set-Content -LiteralPath (Join-Path $releaseDir "SHA256SUMS.txt") `
    -Value $checksumLines -Encoding ASCII

Write-Host ""
Write-Host "构建完成："
Get-ChildItem -LiteralPath $releaseDir | Select-Object Name, Length |
    Format-Table -AutoSize | Out-String | Write-Host
