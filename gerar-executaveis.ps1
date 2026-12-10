$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $ChatPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $ChatPython)) {
        throw 'Crie o ambiente .venv conforme o README.'
    }
    foreach ($ChatApp in @('cliente','espiao','mediador','rpc_gateway')) {
        $ChatMode = if ($ChatApp -eq 'rpc_gateway') { '--console' } else { '--windowed' }
        & $ChatPython -m PyInstaller --noconfirm --onefile $ChatMode --paths . --name $ChatApp "entrada/$ChatApp.py"
        if ($LASTEXITCODE -ne 0) { throw "Falha ao gerar $ChatApp.exe." }
    }
} finally {
    Pop-Location
}
