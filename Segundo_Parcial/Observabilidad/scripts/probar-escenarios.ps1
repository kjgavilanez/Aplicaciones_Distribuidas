# Prueba los tres escenarios de observabilidad desde Windows PowerShell.
# Uso: powershell -ExecutionPolicy Bypass -File .\scripts\probar-escenarios.ps1

$BaseUrl = if ($env:BASE_URL) { $env:BASE_URL } else { "http://localhost:8000/pedidos" }

function Invoke-Escenario {
    param(
        [string]$Titulo,
        [hashtable]$Payload,
        [switch]$EsperarError
    )

    Write-Host ""
    Write-Host "======================================================" -ForegroundColor Cyan
    Write-Host " $Titulo" -ForegroundColor Cyan
    Write-Host "======================================================" -ForegroundColor Cyan

    $json = $Payload | ConvertTo-Json
    try {
        $respuesta = Invoke-RestMethod -Method Post -Uri $BaseUrl `
            -ContentType "application/json" -Body $json
        $respuesta | ConvertTo-Json -Depth 5
    }
    catch {
        $codigo = $_.Exception.Response.StatusCode.value__
        Write-Host "HTTP $codigo" -ForegroundColor Yellow
        if ($_.ErrorDetails.Message) {
            Write-Host $_.ErrorDetails.Message
        } else {
            Write-Host $_.Exception.Message
        }
    }
}

Invoke-Escenario -Titulo "1) ESCENARIO EXITOSO (INFO, HTTP 200)" -Payload @{
    cliente_id  = "CLI-001"
    monto       = 149.99
    escenario   = "exitoso"
    descripcion = "Compra de prueba"
}

Start-Sleep -Seconds 1

Invoke-Escenario -Titulo "2) ESCENARIO LATENCIA (WARNING, ~2.5-3 s)" -Payload @{
    cliente_id = "CLI-002"
    monto      = 89.50
    escenario  = "latencia"
}

Start-Sleep -Seconds 1

Invoke-Escenario -Titulo "3) ESCENARIO ERROR (ERROR, HTTP 402)" -Payload @{
    cliente_id = "CLI-003"
    monto      = 500.00
    escenario  = "error"
}

Write-Host ""
Write-Host "Listo. Espera 15-20 s y revisa Grafana en http://localhost:3000" -ForegroundColor Green
