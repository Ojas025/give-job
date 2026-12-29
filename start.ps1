$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path '.env')) { Copy-Item .env.example .env }
if (Test-Path '.venv\Scripts\python.exe') {
    $python = '.\.venv\Scripts\python.exe'
} else {
    # Reuse installed Python when all dashboard dependencies are already available.
    python -c "import importlib.util as u; import sys; sys.exit(0 if all(u.find_spec(x) for x in ['fastapi','uvicorn','multipart','pymupdf','requests','openpyxl']) else 1)"
    if ($LASTEXITCODE -eq 0) {
        $python = 'python'
    } else {
        python -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Could not create virtual environment (Python 3.11+ required).' }
        $python = '.\.venv\Scripts\python.exe'
        & $python -m pip install -r requirements.txt
        if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
    }
}
Write-Host 'Give Job is starting at http://127.0.0.1:8000'
& $python -m uvicorn main:app --host 127.0.0.1 --port 8000
