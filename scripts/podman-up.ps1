param(
    [switch]$Seed
)

$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".env.container")) {
    throw "Falta .env.container. Copia .env.container.example y completa los valores."
}

$machine = & podman machine inspect --format '{{.State}}' 2>$null
if ($LASTEXITCODE -ne 0 -or ($machine -join "").Trim() -ne "running") {
    Write-Host "Iniciando máquina virtual de Podman..."
    & podman machine start
    if ($LASTEXITCODE -ne 0) {
        throw "No se pudo iniciar la máquina de Podman."
    }
}

$composeArgs = @("compose", "--env-file", ".env.container")

Write-Host "Construyendo y levantando contenedores..."
& podman @composeArgs up -d --build
if ($LASTEXITCODE -ne 0) {
    throw "Falló podman compose up."
}

if ($Seed) {
    Write-Host "Cargando datos demo..."
    & podman @composeArgs exec web python manage.py seed_demo --reset
    if ($LASTEXITCODE -ne 0) {
        throw "Falló seed_demo --reset."
    }
}

Write-Host "Esperando a que la aplicación responda en /health..."
$healthy = $false
for ($i = 1; $i -le 30; $i++) {
    try {
        $response = Invoke-WebRequest -Uri "http://127.0.0.1:8000/health" -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
        if ($response.StatusCode -eq 200) {
            $healthy = $true
            Write-Host "Salud OK: $($response.Content)"
            break
        }
    } catch {
        Start-Sleep -Seconds 2
    }
}
if (-not $healthy) {
    Write-Warning "La aplicación aún no respondió en /health. Revisa: podman compose --env-file .env.container logs web"
}

Write-Host "Contenedores levantados. Estado:"
& podman @composeArgs ps

Write-Host ""
Write-Host "App:            http://localhost:8000"
Write-Host "Perfil demo:    http://localhost:8000/u/danirojas/"
Write-Host "Salud:          http://localhost:8000/health"
Write-Host "Cargar demo:    podman compose --env-file .env.container exec web python manage.py seed_demo --reset"
Write-Host "Logs:           podman compose --env-file .env.container logs -f web"
