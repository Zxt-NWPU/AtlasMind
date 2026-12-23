param([int]$Port = 18762, [switch]$UseSkillsMap, [string]$ModelScopeFile)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if ($ModelScopeFile) {
    $env:ATLAS_MODELSCOPE_FILE = (Resolve-Path -LiteralPath $ModelScopeFile).Path
}
if ($UseSkillsMap) {
    $env:ATLAS_SKILLSMAP_ENV = (Resolve-Path -LiteralPath '../deploy/local/.env').Path
}
if (!$env:ATLAS_SKILLSMAP_ENV -and !$env:DEEPSEEK_API_KEY) {
    throw 'Set DEEPSEEK_API_KEY or run with -UseSkillsMap.'
}
$config = Join-Path $PSScriptRoot 'private/qwen.xml'
$useSaved = !$env:ATLAS_QWEN_KEY -and !$env:ATLAS_QWEN_WORKSPACE -and (Test-Path -LiteralPath $config)
try {
    if ($useSaved) {
        $saved = Import-Clixml -LiteralPath $config
        $env:ATLAS_QWEN_WORKSPACE = $saved.UserName
        $env:ATLAS_QWEN_KEY = $saved.GetNetworkCredential().Password
    }
    if ([bool]$env:ATLAS_QWEN_WORKSPACE -ne [bool]$env:ATLAS_QWEN_KEY) {
        throw 'Provide both ATLAS_QWEN_WORKSPACE and ATLAS_QWEN_KEY.'
    }
    python -m uvicorn atlas.web:app --app-dir services/coach --host 127.0.0.1 --port $Port --no-access-log
} finally {
    if ($useSaved) {
        $env:ATLAS_QWEN_KEY = $null
        $env:ATLAS_QWEN_WORKSPACE = $null
        if ($saved) { $saved.Password.Dispose() }
    }
}
