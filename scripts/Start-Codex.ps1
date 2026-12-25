[CmdletBinding()]
param([switch]$Check, [string]$AppRoot=$env:OCT_CODEX_APP_ROOT)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$env:OCT_CODEX_ROOT=$root
$env:OCT_CODEX_KNOWLEDGE=Join-Path $root 'Knowledge'
$installer=Join-Path $env:OCT_CODEX_KNOWLEDGE 'InstallMD.ps1'
$data=Join-Path $env:LOCALAPPDATA 'OCT-Codex'

function Test-OfflineApp([string]$folder) {
    foreach ($item in 'app\ChatGPT.exe','app\resources\codex.exe') {
        if (![IO.File]::Exists((Join-Path $folder $item))) { return $false }
    }
    return $true
}
function Find-OfflineApp {
    if ($AppRoot) {
        $path=[IO.Path]::GetFullPath($AppRoot)
        if (Test-OfflineApp $path) { return $path }
    }
    $link=Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'OCT Codex Desktop.lnk'
    if ([IO.File]::Exists($link)) {
        $shell=New-Object -ComObject WScript.Shell
        $target=$shell.CreateShortcut($link).TargetPath
        if ($target -and [IO.Path]::GetFileName($target) -eq 'Desktop.cmd') {
            $folder=Split-Path $target
            if (Test-OfflineApp $folder) { return $folder }
        }
    }
    foreach ($folder in "$data\Program","$data\ProgramDesktop-v3","$data\ProgramDesktop-v2","$data\ProgramDesktop",'D:\codex\OCT-Codex-Win64') {
        if (Test-OfflineApp $folder) { return $folder }
    }
}
function Set-LauncherGit([string]$folder) {
    $paths=@()
    if ($folder) { $paths+=Join-Path $folder 'runtime\dependencies\native\git\cmd' }
    if (!(Get-Command git.exe -ErrorAction SilentlyContinue)) {
        $paths+="$env:ProgramFiles\Git\cmd","$env:LOCALAPPDATA\Programs\Git\cmd"
    }
    foreach ($path in $paths) {
        if ([IO.File]::Exists("$path\git.exe")) {
            $env:PATH="$path;$env:PATH"
            break
        }
    }
    $git=Get-Command git.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    if (!$git) { Write-Warning '未找到 Git，版本控制功能可能不可用。' }
    elseif ($Check) { & $git.Source --version }
}
function Sync-Knowledge([string]$directory) {
    $env:CODEX_HOME=$directory
    & $installer -Target Current
    $guide=Join-Path $directory 'AGENTS.md'
    $override=Join-Path $directory 'AGENTS.override.md'
    if ([IO.File]::Exists($override) -and ![string]::IsNullOrWhiteSpace([IO.File]::ReadAllText($override))) { $guide=$override }
    $expected=[IO.File]::ReadAllText((Join-Path $env:OCT_CODEX_KNOWLEDGE 'AGENTS.md')).Trim()
    if (![IO.File]::ReadAllText($guide).Contains($expected)) { throw "全局规则校验失败：$guide" }
    foreach ($doc in Get-ChildItem -LiteralPath "$env:OCT_CODEX_KNOWLEDGE\knowledge\OCT" -File -Filter '*.md') {
        $copy=Join-Path $directory "knowledge\OCT\$($doc.Name)"
        if ([IO.File]::ReadAllText($copy) -cne [IO.File]::ReadAllText($doc.FullName)) { throw "知识文档校验失败：$copy" }
    }
    Write-Host "当前指令文件 $guide"
}

$offline=Find-OfflineApp
if (!$Check) {
    [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
    $storeId=''
    $dir=Join-Path $data 'home'
    if (!$offline) {
        $pkg=Get-AppxPackage -Name OpenAI.Codex -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($pkg) {
            $apps=@((Get-AppxPackageManifest -Package $pkg.PackageFullName).Package.Applications.Application)
            $app=$apps | Where-Object { $_.Executable -match '(ChatGPT|Codex)\.exe$' } | Select-Object -First 1
            if (!$app -and $apps.Count -eq 1) { $app=$apps[0] }
            if (!$app.Id) { throw '无法识别已安装的商店版 Codex。' }
            $storeId=$pkg.PackageFamilyName+'!'+$app.Id
            $offline=$pkg.InstallLocation
            $dir=[Environment]::GetEnvironmentVariable('CODEX_HOME','User')
            if (!$dir) { $dir=[Environment]::GetEnvironmentVariable('CODEX_HOME','Machine') }
            if (!$dir) { $dir=Join-Path $HOME '.codex' }
        }
    }
    $result=@{root=[string]$offline;store=$storeId;home=$dir}
    [Console]::Write(($result | ConvertTo-Json -Compress))
    return
}
Set-LauncherGit $offline
if ($Check) {
    $testDir=Join-Path ([IO.Path]::GetTempPath()) ('oct-codex-check-'+[guid]::NewGuid().ToString('N'))
    Sync-Knowledge (Join-Path $testDir 'home')
    $cli=if ($offline) { Join-Path $offline 'app\resources\codex.exe' } else { (Get-Command codex.exe -ErrorAction SilentlyContinue | Select-Object -First 1).Source }
    if (!$cli) {
        $cli=(Get-ChildItem -Path "$env:LOCALAPPDATA\OpenAI\Codex\bin\*\codex.exe" -File -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
    }
    if (!$cli) { throw '知识库同步通过。未找到 Codex 核心，无法检查实际加载。' }
    $env:OPENAI_API_KEY=$null
    $env:OCT_CODEX_API_KEY=$null
    $oldEncoding=[Console]::OutputEncoding
    # Keep the working directory separate so project discovery cannot mask a missing global guide.
    Push-Location -LiteralPath $testDir
    try {
        [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
        $prompt=& $cli debug prompt-input 'Check instructions' | Out-String
        if ($LASTEXITCODE -or !$prompt.Contains('十月文化') -or !$prompt.Contains('knowledge/OCT/Houdini.md')) { throw 'Codex 没有加载公司规则及知识库索引。' }
        Write-Host 'PASS  Codex 已加载十月文化指令与知识库索引。' -ForegroundColor Green
    } finally { Pop-Location; [Console]::OutputEncoding=$oldEncoding }
    return
}


