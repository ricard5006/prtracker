param(
    [switch]$RemoveVolume
)

$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$composeArgs = @("compose", "--env-file", ".env.container")
if ($RemoveVolume) {
    & podman @composeArgs down -v
} else {
    & podman @composeArgs down
}
if ($LASTEXITCODE -ne 0) {
    throw "Falló podman compose down."
}

Write-Host "Contenedores detenidos. Los datos de PostgreSQL se conservan salvo que hayas usado -RemoveVolume."
