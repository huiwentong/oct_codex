$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
foreach ($relative in 'bin\oct-codex.cmd','scripts\Start-Codex.ps1','scripts\launcher.py','scripts\backend.py','scripts\Gateway.ps1','installer\Codex-Win64.zip','installer\Codex-Win64.zip.sha256','Knowledge\InstallMD.ps1','Knowledge\AGENTS.md') {
    if (![IO.File]::Exists((Join-Path $root $relative))) { throw "Missing $relative" }
}
if ($env:REZ_BUILD_INSTALL -eq '1') {
    $out=$env:REZ_BUILD_INSTALL_PATH
    if (!$out) { throw 'REZ_BUILD_INSTALL_PATH is not set.' }
    [void][IO.Directory]::CreateDirectory($out)
    foreach ($name in 'bin','scripts','Knowledge','installer','README.md') {
        Copy-Item -LiteralPath (Join-Path $root $name) -Destination $out -Recurse -Force
    }
}

