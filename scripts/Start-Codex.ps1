[CmdletBinding()]
param([switch]$Check)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$env:OCT_CODEX_ROOT=$root
$env:OCT_CODEX_KNOWLEDGE=Join-Path $root 'Knowledge'
$installer=Join-Path $env:OCT_CODEX_KNOWLEDGE 'InstallMD.ps1'
$data=Join-Path $env:LOCALAPPDATA 'OCT-Codex'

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
    & $installer -Target Current -PrimaryHome $directory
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

$offline=Join-Path $data 'Program'
$cli=Join-Path $offline 'app\resources\codex.exe'
if (![IO.File]::Exists($cli)) { throw '未安装 OCT 离线版，请先运行 oct-codex。' }
Set-LauncherGit $offline
if ($Check) {
    $testDir=Join-Path ([IO.Path]::GetTempPath()) ('oct-codex-check-'+[guid]::NewGuid().ToString('N'))
    Sync-Knowledge (Join-Path $testDir 'home')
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


