# ============================================================
# Vertex-FinGuard | Orquestador Local Compliance (FastAPI 8002 + Angular 22)
# Vertex Coders LLC
# ============================================================

$ErrorActionPreference = "Stop"

$RootDir     = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe   = Join-Path $RootDir ".env\Scripts\python.exe"
$DbPath      = Join-Path $RootDir "data\vertex_finguard.duckdb"
$FrontendDir = Join-Path $RootDir "frontend"

Write-Host "`n[+] Iniciando entorno Compliance Vertex-FinGuard..." -ForegroundColor Cyan

# 1. Validar entorno virtual Python
if (-not (Test-Path $PythonExe)) {
    Write-Host "[!] No se encontro el entorno virtual en: $PythonExe" -ForegroundColor Red
    exit 1
}

# 2. Validar bóveda DuckDB (CFPB)
if (-not (Test-Path $DbPath)) {
    Write-Host "[!] No se encontro vertex_finguard.duckdb. Ejecuta primero:" -ForegroundColor Yellow
    Write-Host "    python .\scripts\build_finguard_dataset.py" -ForegroundColor Yellow
    exit 1
}

# 3. Pre-flight check a LM Studio (puerto 1234)
try {
    $null = Invoke-RestMethod -Uri "http://127.0.0.1:1234/v1/models" -Method Get -TimeoutSec 2
    Write-Host "[OK] LM Studio detectado en http://127.0.0.1:1234" -ForegroundColor Green
} catch {
    Write-Host "[!] Aviso: LM Studio no responde en 127.0.0.1:1234." -ForegroundColor Yellow
    Write-Host "    Asegurate de cargar 'vertex-finguard-2b' y encender el servidor local." -ForegroundColor Yellow
}

# 4. Levantar Backend FastAPI (puerto 8002)
Write-Host "[+] Levantando FastAPI en http://127.0.0.1:8002 ..." -ForegroundColor Cyan
$ApiArgs = @(
    "-NoExit",
    "-Command",
    "Set-Location '$RootDir'; & '$PythonExe' -m uvicorn api.main:app --host 127.0.0.1 --port 8002 --reload"
)
Start-Process powershell -ArgumentList $ApiArgs

# 5. Levantar Consola Compliance Angular 22 (puerto 4200)
Write-Host "[+] Levantando Consola Compliance Angular 22 en http://localhost:4200 ..." -ForegroundColor Cyan
$UiArgs = @(
    "-NoExit",
    "-Command",
    "Set-Location '$FrontendDir'; npx ng serve --open"
)
Start-Process powershell -ArgumentList $UiArgs

Write-Host "`n[OK] Servicios Compliance lanzados:" -ForegroundColor Green
Write-Host "     - Swagger API        : http://127.0.0.1:8002/docs"
Write-Host "     - Consola Compliance : http://localhost:4200`n"