param([int]$Port = 18762, [switch]$UseSkillsMap)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if ($UseSkillsMap) {
    $env:ATLAS_SKILLSMAP_ENV = (Resolve-Path -LiteralPath '../deploy/local/.env').Path
}
if (!$env:ATLAS_SKILLSMAP_ENV -and !$env:DEEPSEEK_API_KEY) {
    throw 'Set DEEPSEEK_API_KEY or run with -UseSkillsMap.'
}
python -m uvicorn atlas.web:app --app-dir services/coach --host 127.0.0.1 --port $Port --no-access-log
