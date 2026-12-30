param([ValidateSet('Launch','Personal')][string]$Action,[Parameter(Mandatory)][string]$HomeDir)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$env:PSModulePath="$PSHOME\Modules"
Import-Module "$PSHOME\Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1"
$env:CODEX_HOME=$dir=$HomeDir
$Offline=$true
$keyPath=Join-Path $dir 'oct.key'
$file = Join-Path $dir 'config.toml'
$history = Join-Path $dir 'oct-gateway-history'
$modeFile = Join-Path $dir 'oct-personal.mode'
$utf = [Text.UTF8Encoding]::new($false,$true)
$choices = @('low','medium','high')
$labels = @{low='Light';medium='Medium';high='High'}
function Read-GatewayKey {
    if (!$Offline) { return [Environment]::GetEnvironmentVariable('OCT_CODEX_API_KEY','User') }
    if (![IO.File]::Exists($keyPath)) { return $null }
    $sec=ConvertTo-SecureString ([IO.File]::ReadAllText($keyPath))
    try { return [Net.NetworkCredential]::new('', $sec).Password } finally { $sec.Dispose() }
}
function Write-GatewayKey($value) {
    if ($Offline) {
        if ($null -eq $value) { [IO.File]::Delete($keyPath) }
        else {
            $sec=ConvertTo-SecureString $value -AsPlainText -Force
            try { [IO.File]::WriteAllText($keyPath,(ConvertFrom-SecureString $sec),$utf) } finally { $sec.Dispose() }
        }
    } else { [Environment]::SetEnvironmentVariable('OCT_CODEX_API_KEY',$value,'User') }
    if ((Read-GatewayKey) -cne $value) { throw '用户密钥回读校验失败。' }
}
function Get-GatewayState {
    $data = if ([IO.File]::Exists($file)) { [Convert]::ToBase64String([IO.File]::ReadAllBytes($file)) } else { $null }
    try { $savedKey=Read-GatewayKey }
    catch {
        if (!$Offline -or ![IO.File]::Exists($keyPath)) { throw }
        Write-Warning '本机无法解密旧密钥，将备份原密文。请重新提供有效密钥。'
        return [pscustomobject]@{config=$data;key=$null;unreadable=[Convert]::ToBase64String([IO.File]::ReadAllBytes($keyPath))}
    }
    [pscustomobject]@{config=$data; key=$savedKey}
}
function Save-Snapshot($state,$name) {
    $json = ConvertTo-Json -InputObject $state -Compress
    $secret = ConvertTo-SecureString -String $json -AsPlainText -Force
    try { $cipher = ConvertFrom-SecureString -SecureString $secret } finally { $secret.Dispose() }
    $tmp = "$name.$([guid]::NewGuid()).tmp"
    [IO.File]::WriteAllText($tmp,$cipher,$utf)
    [IO.File]::Move($tmp,$name)
}
function Read-Snapshot($name) {
    $secret = ConvertTo-SecureString -String ([IO.File]::ReadAllText($name,$utf))
    try { $obj = [Net.NetworkCredential]::new('', $secret).Password | ConvertFrom-Json } finally { $secret.Dispose() }
    if (!$obj.PSObject.Properties['config'] -or !$obj.PSObject.Properties['key']) { throw '备份无效。' }
    return $obj
}
function Set-GatewayState($state) {
    if ($null -eq $state.config) {
        if ([IO.File]::Exists($file)) { [IO.File]::Delete($file) }
    } else {
        $tmp = "$file.$([guid]::NewGuid()).tmp"
        [IO.File]::WriteAllBytes($tmp,[Convert]::FromBase64String($state.config))
        if ([IO.File]::Exists($file)) { [IO.File]::Replace($tmp,$file,"$tmp.previous"); [IO.File]::Delete("$tmp.previous") }
        else { [IO.File]::Move($tmp,$file) }
    }
    if ($Offline -and $null -ne $state.unreadable) {
        [IO.File]::WriteAllBytes($keyPath,[Convert]::FromBase64String($state.unreadable))
    } elseif ($Offline -or (Read-GatewayKey) -cne $state.key) { Write-GatewayKey $state.key }
}
function New-GatewayCatalog($id,$effort) {
    $m=$null
    try {
        $cache = [IO.File]::ReadAllText((Join-Path $dir 'models_cache.json'),$utf) | ConvertFrom-Json
        foreach ($slug in @($id,($id.Split('/')[-1]))) {
            $m=$cache.models | Where-Object { $_.slug -ceq $slug } | Select-Object -First 1
            if ($m) { break }
        }
    } catch { $m=$null }
    if (!$m -and $id -ceq 'TokenSwitch/gpt-6.3-astra' -and $PSScriptRoot -and (Test-Path -LiteralPath "$PSScriptRoot\models.json")) {
        $m=([IO.File]::ReadAllText("$PSScriptRoot\models.json",$utf) | ConvertFrom-Json).models[0]
    }
    if (!$m) {
        Write-Host '没有匹配的模型缓存，使用基础模型目录。'
        $m=[pscustomobject]@{base_instructions='Assist the user with software development.';shell_type='shell_command';priority=0;support_verbosity=$false;truncation_policy=@{mode='tokens';limit=10000};experimental_supported_tools=@()}
    }
    $levels = @(foreach ($level in $choices) { [pscustomobject]@{effort=$level;description=$labels[$level]} })
    $props=@{slug=$id;display_name=$id;visibility='list';supported_in_api=$true;default_reasoning_level=$effort;supported_reasoning_levels=$levels;upgrade=$null}
    foreach ($k in $props.Keys) { Add-Member -InputObject $m -NotePropertyName $k -NotePropertyValue $props[$k] -Force }
    ConvertTo-Json -InputObject @{models=@($m)} -Depth 90
}
function Get-OfflineDefaults {
    return @"
approval_policy = "on-request"
sandbox_mode = "workspace-write"
[analytics]
enabled = false
[windows]
sandbox = "unelevated"
"@
}
function New-GatewayConfig($old,$id,$effort,$catalog) {
    $text = if ($old.config) { $utf.GetString([Convert]::FromBase64String($old.config)).TrimStart([char]0xfeff) } else { '' }
    if (!$text) {
        $text=Get-OfflineDefaults
    }
    $parts = [regex]::new('(?m)^(?=[ \t]*\[)').Split($text,2)
    $root=$parts[0]
    $root=$root -creplace '(?m)^[ \t]*(["'']?)(check_for_update_on_startup|web_search)\1[ \t]*=[ \t]*(?:true|false|"[^"\r\n]*"|''[^''\r\n]*'')[ \t]*(?:#[^\r\n]*)?(?:\r?\n|\z)',''
    $root='check_for_update_on_startup = false'+[Environment]::NewLine+'web_search = "disabled"'+[Environment]::NewLine+$root
    $tables=if ($parts.Length -gt 1) { $parts[1] } else { '' }
    $keys='model|model_provider|model_catalog_json|model_reasoning_effort'
    $pattern='(?m)^[ \t]*(["'']?)('+$keys+')\1[ \t]*=[ \t]*(?:"[^"\r\n]*"|''[^''\r\n]*'')[ \t]*(?:#[^\r\n]*)?(?:\r?\n|\z)'
    $root=$root -creplace $pattern,''
    if ($root -cmatch ('(?m)^[ \t]*["'']?('+$keys+')["'']?[ \t]*=')) { throw '模型字段格式无法识别，已停止。' }
    $provider = @"
[model_providers.oct_tokenswitch]
name = "OCT TokenSwitch"
base_url = "http://192.168.16.66/v1"
wire_api = "responses"
requires_openai_auth = false
env_key = "OCT_CODEX_API_KEY"
"@
    $reserved='(?ms)^[ \t]*\[[ \t]*model_providers[ \t]*\.[ \t]*["'']?oct_tokenswitch["'']?[ \t]*(?:\.[ \t]*["'']?auth["'']?)?[ \t]*\][^\n]*(?:\n|\z).*?(?=^[ \t]*\[|\z)'
    $tables=$tables -creplace $reserved,''
    if ($tables -cmatch '(?m)^[ \t]*\[[ \t]*model_providers\s*\.\s*["'']?oct_tokenswitch["'']?\s*\.') { throw '检测到额外的 OCT 网关子表，已停止以保护原设置。' }
    $lines = @('model = "'+$id+'"'; 'model_provider = "oct_tokenswitch"'; 'model_reasoning_effort = "'+$effort+'"'; 'model_catalog_json = "'+$catalog.Replace('\','/')+'"'; ($root+$tables).TrimEnd(); $provider; '')
    return $lines -join [Environment]::NewLine
}

function New-PersonalConfig($old) {
    if (!$old.config) {
        return ("check_for_update_on_startup = false`nweb_search = `"disabled`"`n" + (Get-OfflineDefaults))
    }
    $text=$utf.GetString([Convert]::FromBase64String($old.config)).TrimStart([char]0xfeff)
    $parts=[regex]::new('(?m)^(?=[ \t]*\[)').Split($text,2)
    $root=$parts[0]
    $tables=if ($parts.Length -gt 1) { $parts[1] } else { '' }
    # Only the OCT launcher owns these model selections when its provider is active.
    if ($root -cmatch '(?m)^[ \t]*["'']?model_provider["'']?[ \t]*=[ \t]*["'']oct_tokenswitch["'']') {
        $root=$root -creplace '(?m)^[ \t]*["'']?(model|model_provider|model_catalog_json|model_reasoning_effort|api_key|apikey|sg_api_key|experimental_bearer_token|bearer_token)["'']?[ \t]*=[^\r\n]*(?:\r?\n|\z)',''
    }
    $tables=$tables -creplace '(?ms)^[ \t]*\[[ \t]*["'']?model_providers["'']?[ \t]*\.[ \t]*["'']?oct_tokenswitch["'']?[ \t]*(?:\.[^\]\r\n]+)?\][^\n]*(?:\n|\z).*?(?=^[ \t]*\[|\z)',''
    return ($root+$tables)
}

function Fail-Launch([string]$message) {
    [Console]::WriteLine("OCT_ERROR $message")
    exit 1
}
function Test-GlobalInstructions {
    # Use an empty working directory so a project AGENTS.md cannot satisfy the check.
    $probe=Join-Path ([IO.Path]::GetTempPath()) ('oct-prompt-'+[guid]::NewGuid())
    [void][IO.Directory]::CreateDirectory($probe)
    $encoding=[Console]::OutputEncoding
    Push-Location -LiteralPath $probe
    try {
        [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
        $raw=& $cli debug prompt-input 'Check instructions' 2>$null | Out-String
        if ($LASTEXITCODE) { return $false }
        $guide=[IO.File]::ReadAllText("$PSScriptRoot\..\Knowledge\AGENTS.md",$utf).Trim().Replace("`r`n","`n")
        $block="<!-- OCT-CULTURE:BEGIN -->`n$guide`n<!-- OCT-CULTURE:END -->"
        foreach ($message in ($raw | ConvertFrom-Json)) {
            foreach ($part in $message.content) {
                if ($part.type -eq 'input_text' -and $part.text.Replace("`r`n","`n").Contains($block)) { return $true }
            }
        }
        return $false
    } finally {
        Pop-Location
        [Console]::OutputEncoding=$encoding
        if (![IO.Directory]::GetFileSystemEntries($probe).Length) { [IO.Directory]::Delete($probe) }
    }
}
$request=[Console]::In.ReadToEnd() | ConvertFrom-Json
$appRoot=$request.root
$key=$request.key
$id=$request.id
$effort=$request.effort
$personal=$Action -eq 'Personal'
if (!$personal -and (!$key -or $key -cnotmatch '^[!-~]+$' -or $id -cnotmatch '^[a-zA-Z0-9_][a-zA-Z0-9_./:+@-]*$' -or $effort -notin $choices)) {
    Fail-Launch '密钥、模型或思考等级无效。'
}
if (Get-Process -Name ChatGPT,Codex -ErrorAction SilentlyContinue | Where-Object {
    $_.Path -and $_.Path.StartsWith($appRoot+'\',[StringComparison]::OrdinalIgnoreCase) -and $_.Path -notlike '*\resources\*'
}) { Fail-Launch '请先完全退出已运行的 Codex（含托盘），再点击启动。' }
$cli="$appRoot\app\resources\codex.exe"
$desktop="$appRoot\app\ChatGPT.exe"
if (![IO.File]::Exists($cli)) { Fail-Launch '未找到当前版本的 Codex 核心，无法验证全局规则。' }
if (![IO.File]::Exists($desktop)) { Fail-Launch '安装程序不完整。' }
$env:OCT_CODEX_API_KEY=$null
if (!$personal) {
    $env:OCT_CODEX_API_KEY=$key
    $env:NO_PROXY=(@('192.168.16.66','127.0.0.1','localhost')+@($env:NO_PROXY -split ','| Where-Object {$_})|Select-Object -Unique) -join ','
}
$env:OPENAI_API_KEY=$null
$env:OPENAI_BASE_URL=$null
$env:CODEX_API_KEY=$null
$old=Get-GatewayState
$wasPersonal=[IO.File]::Exists($modeFile)
if ($personal) {
    $config=New-PersonalConfig $old
    $target=[pscustomobject]@{config=[Convert]::ToBase64String($utf.GetBytes($config));key=$null}
} else {
    $tag=(Get-Date -Format 'yyyyMMddHHmmssfffffff')+'-'+[guid]::NewGuid().ToString('N')
    [void][IO.Directory]::CreateDirectory($history)
    $backup=Join-Path $history "$tag.undo"
    $catalog=Join-Path $history "$tag.json"
    $config=New-GatewayConfig $old $id $effort $catalog
    $json=New-GatewayCatalog $id $effort
    $target=[pscustomobject]@{config=[Convert]::ToBase64String($utf.GetBytes($config));key=$key}
    Save-Snapshot $old $backup
    $check=Read-Snapshot $backup
    if ($check.config -cne $old.config -or $check.key -cne $old.key) { Fail-Launch '原配置备份校验失败。' }
    [IO.File]::WriteAllText($catalog,$json,$utf)
}
if ((Get-GatewayState).config -cne $old.config) { Fail-Launch '配置已发生变化，请重新启动。' }
$failure='配置验证或桌面启动失败，已回退配置。请检查 Codex 安装和配置目录。'
try {
    Set-GatewayState $target
    if ($personal -and ([IO.File]::Exists($keyPath) -or (Get-GatewayState).config -cne $target.config)) {
        throw 'Gateway cleanup failed'
    }
    & $cli features list 2>&1 | Out-Null
    if ($LASTEXITCODE) {throw 'CLI validation failed'}
    $failure="未能确认 Codex 加载完整全局规则，已回退配置。请检查 $dir 下的 AGENTS.md、覆盖文件和指令长度限制。"
    if (!(Test-GlobalInstructions)) { throw 'Global instructions missing' }
    $failure='桌面启动失败，已回退配置。请检查 Codex 安装和配置目录。'
    $data=Split-Path $dir
    $dep="$appRoot\runtime\dependencies"
    $env:CODEX_CLI_PATH=$cli
    $env:PATH="$appRoot\app\resources;$dep\native\git\cmd;$dep\native\powershell;$dep\node\bin;$dep\python;$dep\python\Scripts;$env:PATH"
    $env:NODE_PATH="$dep\node\node_modules"
    [void][IO.Directory]::CreateDirectory("$data\Work")
    if ($personal -and !$wasPersonal) { [IO.File]::WriteAllText($modeFile,'personal',$utf) }
    if (!$personal -and $wasPersonal) { [IO.File]::Delete($modeFile) }
    Start-Process -FilePath $desktop -ArgumentList ('--user-data-dir="'+$data+'\Profile"') -WorkingDirectory "$data\Work"
} catch {
    Set-GatewayState $old
    if ($wasPersonal) { [IO.File]::WriteAllText($modeFile,'personal',$utf) }
    else { [IO.File]::Delete($modeFile) }
    if (!$personal) { [IO.File]::Move($backup,$backup+'.failed') }
    Fail-Launch $failure
}
