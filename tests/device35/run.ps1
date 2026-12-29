$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$env:PYTHONPATH = Join-Path $repo 'services\coach'
$env:PYTHONUTF8 = '1'
if (-not $env:ANDROID_HOME -and -not $env:ANDROID_SDK_ROOT -and $env:LOCALAPPDATA) {
  $candidate = Join-Path $env:LOCALAPPDATA 'Android\Sdk'
  if (Test-Path -LiteralPath $candidate) { $env:ANDROID_HOME = $candidate }
}
$python = $env:DEVICE35_PYTHON
if (-not $python -and $env:VIRTUAL_ENV) {
  $python = Join-Path $env:VIRTUAL_ENV 'Scripts\python.exe'
}
if (-not $python) {
  $candidate = Join-Path $repo '.venv\Scripts\python.exe'
  if (Test-Path -LiteralPath $candidate) { $python = $candidate }
  else { $python = (Get-Command python.exe -CommandType Application).Source }
}
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Set DEVICE35_PYTHON to a Python executable.' }
& $python -B (Join-Path $PSScriptRoot 'run.py')
exit $LASTEXITCODE
