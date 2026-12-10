param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('cliente','espiao','mediador','rpc_gateway')]
    [string]$Componente
)

$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $ChatPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $ChatPython)) {
        throw 'Crie o ambiente .venv e instale requirements.txt conforme o README.'
    }
    & $ChatPython -m "chat_monitor.$Componente"
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
