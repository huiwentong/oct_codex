param([ValidateSet('All','Offline','Personal','Current','Build')][string]$Target='All',
      [string]$PrimaryHome)
$ErrorActionPreference='Stop'
function Assert-LocalMDPath([string]$Path) {
    if ($Path -notmatch '^[A-Za-z]:[\\/]' -or $Path -match '^[IW]:') {
        throw "已停止。不能写入网络路径、I 盘、W 盘或不明确的路径：$Path。只允许在本地固定磁盘写入。"
    }
    $full=[IO.Path]::GetFullPath($Path)
    $root=[IO.Path]::GetPathRoot($full)
    if ([IO.DriveInfo]::new($root).DriveType -ne [IO.DriveType]::Fixed) {
        throw "已停止。无法确认目标为本地固定磁盘：$Path"
    }
    $cursor=$root
    foreach ($part in $full.Substring($root.Length).Split('\')) {
        if (!$part) { continue }
        $cursor=[IO.Path]::Combine($cursor,$part)
        try { $attr=[IO.File]::GetAttributes($cursor) }
        catch [IO.FileNotFoundException] { break }
        catch [IO.DirectoryNotFoundException] { break }
        if ($attr -band [IO.FileAttributes]::ReparsePoint) {
            throw "已停止。路径包含链接或挂载点，无法确认实际目标：$cursor"
        }
    }
}
if ($Target -eq 'Build') {
    $zip=Join-Path (Split-Path $PSScriptRoot) 'OCT-Codex-MD.zip'
    Assert-LocalMDPath $zip
    Push-Location -LiteralPath $PSScriptRoot
    try {
        Compress-Archive -Path 'AGENTS.md','knowledge','InstallMD.ps1','InstallMD.cmd','BuildMD.cmd','README.md' -DestinationPath $zip -Force
        Write-Host $zip
    } finally { Pop-Location }
    return
}
$offline=Join-Path $env:LOCALAPPDATA 'OCT-Codex\home'
$personal=Join-Path $HOME '.codex'
if ($Target -eq 'All') {
    $homes=@($PrimaryHome,$offline,$personal,$env:CODEX_HOME,
        [Environment]::GetEnvironmentVariable('CODEX_HOME','User'),
        [Environment]::GetEnvironmentVariable('CODEX_HOME','Machine'))
    $paths=@($homes | Where-Object { $_ } | ForEach-Object {
        Assert-LocalMDPath $_
        [IO.Path]::GetFullPath($_).TrimEnd('\')
    } | Sort-Object -Unique)
    $items=@('AGENTS.md','AGENTS.override.md','knowledge\OCT','oct-md-backups')
    $items+=@(Get-ChildItem -LiteralPath "$PSScriptRoot\knowledge\OCT" -File -Filter '*.md' |
        ForEach-Object { "knowledge\OCT\$($_.Name)" })
    foreach ($path in $paths) {
        foreach ($item in $items) { Assert-LocalMDPath (Join-Path $path $item) }
    }
    foreach ($path in $paths) {
        try { & $PSCommandPath -Target Current -PrimaryHome $path }
        catch {
            [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
            [Console]::WriteLine("OCT_ERROR 知识库同步失败：$path")
            throw
        }
    }
    return
}
$dest=switch ($Target) { 'Offline' {$offline} 'Personal' {$personal} 'Current' {if ($PrimaryHome) {$PrimaryHome} else {$env:CODEX_HOME}} }
if (!$dest -or ![IO.Path]::IsPathRooted($dest)) { throw '无法确定 Codex 主目录。' }
Assert-LocalMDPath $dest
$dest=[IO.Path]::GetFullPath($dest)
foreach ($sub in 'AGENTS.md','AGENTS.override.md','knowledge\OCT','oct-md-backups') {
    Assert-LocalMDPath ([IO.Path]::Combine($dest,$sub))
}
$utf=[Text.UTF8Encoding]::new($false,$true)
$start='<!-- OCT-CULTURE:BEGIN -->'
$end='<!-- OCT-CULTURE:END -->'
$nl=[Environment]::NewLine
$source=Join-Path $PSScriptRoot 'knowledge\OCT'
$notes=@(Get-ChildItem -LiteralPath $source -File -Filter '*.md')
$guide=[IO.File]::ReadAllText((Join-Path $PSScriptRoot 'AGENTS.md'),$utf).Trim()
if (!$guide -or !$notes.Count -or $guide.Contains($start) -or $guide.Contains($end)) { throw '知识库源文件为空或包含安装标记。' }
$links=[regex]::Matches($guide,'knowledge/OCT/([^\s/|]+\.md)')
foreach ($link in $links) {
    if ($link.Groups[1].Value -cnotin $notes.Name) { throw "知识库缺少 $($link.Value)" }
}
$plan=[ordered]@{}
foreach ($note in $notes) {
    Assert-LocalMDPath ([IO.Path]::Combine($dest,'knowledge\OCT',$note.Name))
    $text=[IO.File]::ReadAllText($note.FullName,$utf)
    if (![string]::IsNullOrWhiteSpace($text)) { $plan["knowledge\OCT\$($note.Name)"]=$text }
    else { throw "空文件 $($note.Name)" }
}
$block=$start+$nl+$guide+$nl+$end
foreach ($name in 'AGENTS.md','AGENTS.override.md') {
    $path=Join-Path $dest $name
    $old=if ([IO.File]::Exists($path)) {[IO.File]::ReadAllText($path,$utf)} else {''}
    if ($name -eq 'AGENTS.override.md' -and [string]::IsNullOrWhiteSpace($old)) { continue }
    $a=$old.IndexOf($start)
    $b=$old.IndexOf($end)
    if ($a -eq -1 -and $b -eq -1) {
        $plan[$name]=if ($old.Length) { $old+$nl+$nl+$block+$nl } else { $block+$nl }
    } elseif ($a -ge 0 -and $b -gt $a -and $a -eq $old.LastIndexOf($start) -and $b -eq $old.LastIndexOf($end)) {
        $plan[$name]=$old.Substring(0,$a)+$block+$old.Substring($b+$end.Length)
    } else { throw "$path 中的公司标记不完整或重复，未写入。" }
}
$backup=Join-Path $dest ('oct-md-backups\'+(Get-Date -Format 'yyyyMMdd-HHmmss-fffffff'))
$changed=@()
foreach ($item in $plan.GetEnumerator()) {
    $path=Join-Path $dest $item.Key
    if ([IO.File]::Exists($path)) {
        if ([IO.File]::ReadAllText($path,$utf) -ceq $item.Value) { continue }
        $save=Join-Path $backup $item.Key
        [void][IO.Directory]::CreateDirectory((Split-Path $save))
        [IO.File]::Copy($path,$save)
    }
    $changed+=$item.Key
}
$written=@()
try {
    foreach ($name in $changed) {
        $path=Join-Path $dest $name
        [void][IO.Directory]::CreateDirectory((Split-Path $path))
        $tmp="$path.$([guid]::NewGuid()).tmp"
        try {
            [IO.File]::WriteAllText($tmp,$plan[$name],$utf)
            if ([IO.File]::Exists($path)) { [IO.File]::Replace($tmp,$path,"$tmp.previous") }
            else { [IO.File]::Move($tmp,$path) }
            $written+=$name
            if ([IO.File]::Exists("$tmp.previous")) { [IO.File]::Delete("$tmp.previous") }
        } finally { if ([IO.File]::Exists($tmp)) { [IO.File]::Delete($tmp) } }
    }
    foreach ($name in $plan.Keys) {
        $path=Join-Path $dest $name
        if (![IO.File]::ReadAllText($path,$utf).Equals($plan[$name])) { throw "内容校验失败：$path" }
    }
} catch {
    foreach ($name in $written) {
        $save=Join-Path $backup $name
        $path=Join-Path $dest $name
        if ([IO.File]::Exists($save)) { [IO.File]::Copy($save,$path,$true) } else { [IO.File]::Delete($path) }
    }
    throw
}
Write-Host "十月文化知识库已就绪，更新 $($written.Count) 个 Markdown 文件。目录 $dest" -ForegroundColor Green
if ([IO.Directory]::Exists($backup)) { Write-Host "旧文档备份 $backup" }
Write-Host '重启 Codex 并新建会话后使用。'
