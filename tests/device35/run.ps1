$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$env:PYTHONPATH = Join-Path $repo 'services\coach'
$env:PYTHONUTF8 = '1'
if (-not $env:ANDROID_HOME -and -not $env:ANDROID_SDK_ROOT) {
  $candidate = 'C:\Users\Lenovo\AppData\Local\Android\Sdk'
  if (Test-Path $candidate) { $env:ANDROID_HOME = $candidate }
}
if (-not $env:JAVA_HOME -and (Test-Path 'D:\JAVA\jdk21')) { $env:JAVA_HOME = 'D:\JAVA\jdk21' }
$python = $null
$candidates = @(
  (Join-Path $repo '.venv\Scripts\python.exe'),
  'D:\Code\软创\AtlasMind\.venv\Scripts\python.exe'
)
foreach ($candidate in $candidates) {
  if (Test-Path $candidate) { $python = $candidate; break }
}
if (-not $python) {
  $command = Get-Command python.exe -ErrorAction SilentlyContinue
  if ($command) { $python = $command.Source }
}
if (-not $python) { throw 'Python 3 is required. Set PATH or use the project virtual environment.' }
& $python (Join-Path $PSScriptRoot 'run.py')
exit $LASTEXITCODE
