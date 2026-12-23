# Windows DPAPI binds the encrypted API key to this user and machine.
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Use the ATLAS_QWEN_WORKSPACE and ATLAS_QWEN_KEY environment variables on other systems.' }
$workspace = (Read-Host 'Beijing Workspace ID').Trim()
if ($workspace -notmatch '^[a-zA-Z0-9-]{1,63}$' -or $workspace.StartsWith('sk-')) { throw 'Check the Workspace ID.' }
$key = Read-Host 'Bailian API Key' -AsSecureString
try {
    if ($key.Length -lt 10) { throw 'Check your API key.' }
    $directory = Join-Path $PSScriptRoot 'private'
    [void](New-Item -ItemType Directory -Force -Path $directory)
    $target = Join-Path $directory 'qwen.xml'
    $temporary = Join-Path $directory ([guid]::NewGuid().ToString() + '.xml')
    [pscredential]::new($workspace, $key) | Export-Clixml -LiteralPath $temporary
    Move-Item -LiteralPath $temporary -Destination $target -Force
    Write-Host 'Saved locally. Restart AtlasMind to enable Qwen.'
} finally {
    $key.Dispose()
}
