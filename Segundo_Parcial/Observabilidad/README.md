# Observabilidad de una aplicacion distribuida con Grafana Tempo, Loki y OpenTelemetry

Sistema distribuido de **gestion de pedidos y procesamiento de pagos** compuesto por dos
microservicios FastAPI independientes (`servicio-pedidos` y `servicio-pagos`) que se
comunican por HTTP/REST propagando el contexto de traza W3C (`traceparent`).

La telemetria se envia a un **OpenTelemetry Collector**, que exporta las trazas a
**Grafana Tempo**. Los logs estructurados en JSON se envian directamente a **Grafana Loki**
y quedan correlacionados con las trazas mediante el `trace_id`. Todo se visualiza en
**Grafana**.

---

## 1. Arquitectura

```mermaid
flowchart LR
    C[Cliente / curl] -->|POST /pedidos| P[servicio-pedidos :8000]
    P -->|POST /pagos + traceparent| G[servicio-pagos :8001]
    P -.->|OTLP gRPC :4317| OC[OpenTelemetry Collector]
    G -.->|OTLP gRPC :4317| OC
    OC -->|OTLP gRPC| T[(Grafana Tempo :3200)]
    P -.->|JSON logs HTTP push| L[(Grafana Loki :3100)]
    G -.->|JSON logs HTTP push| L
    GF[Grafana :3000] --> T
    GF --> L
```

### Flujo de una peticion

1. El cliente llama `POST http://localhost:8000/pedidos`.
2. `servicio-pedidos` crea un span `crear_pedido` (hijo del span HTTP del servidor) y
   llama a `servicio-pagos` con `httpx`.
3. La instrumentacion de `httpx` inyecta automaticamente `traceparent`; el mismo
   `trace_id` continua en `servicio-pagos`.
4. `servicio-pagos` crea el span `procesar_pago` y simula el escenario solicitado.
5. Los spans viajan por OTLP al Collector y de ahi a Tempo.
6. Cada log JSON incluye `trace_id` y `span_id`; se envia a Loki y desde ahi se puede
   saltar a la traza exacta en Tempo.

### Estructura de carpetas

```text
Observabilidad/
├── docker-compose.yml
├── README.md
├── .gitignore
├── docs/
│   └── capturas/                       # Capturas para el repositorio
│       └── .gitkeep
├── infra/
│   ├── otel-collector-config.yaml      # Receiver OTLP -> exporter Tempo
│   ├── tempo.yaml                      # Tempo single binary, storage local
│   ├── loki-config.yaml                # Loki single binary, TSDB + filesystem
│   └── grafana/
│       └── provisioning/
│           └── datasources/
│               └── grafana-datasources.yaml  # Tempo + Loki y correlacion
├── scripts/
│   ├── probar-escenarios.sh            # Linux / macOS / Git Bash / WSL
│   └── probar-escenarios.ps1           # Windows PowerShell
├── servicio-pedidos/
│   ├── Dockerfile
│   ├── .dockerignore
│   ├── requirements.txt
│   ├── logging_setup.py                # JSON logs + envio asincrono a Loki
│   ├── telemetry.py                    # TracerProvider + instrumentacion
│   └── main.py                         # API de pedidos
└── servicio-pagos/
    ├── Dockerfile
    ├── .dockerignore
    ├── requirements.txt
    ├── logging_setup.py
    ├── telemetry.py
    └── main.py                         # API de pagos y escenarios
```

### Puertos

| Componente | Puerto host | Uso |
|---|---|---|
| Grafana | 3000 | UI de trazas y logs |
| Tempo | 3200 | API HTTP de Tempo |
| Loki | 3100 | Push y consultas de logs |
| OTel Collector | 4317 / 4318 | OTLP gRPC / HTTP |
| servicio-pedidos | 8000 | API de pedidos y Swagger |
| servicio-pagos | 8001 | API de pagos y Swagger |

---

## 2. Requisitos

- Docker Desktop (Windows/macOS) o Docker Engine + Compose v2 (Linux).
- 4 GB de RAM libres como minimo.
- Puertos `3000`, `3100`, `3200`, `4317`, `4318`, `8000` y `8001` disponibles.

Verificar:

```bash
docker --version
docker compose version
```

---

## 3. Puesta en marcha

```bash
cd Observabilidad
docker compose up -d --build
```

Ver el estado de los contenedores:

```bash
docker compose ps
```

Ver logs de un servicio:

```bash
docker compose logs -f servicio-pedidos
docker compose logs -f servicio-pagos
docker compose logs -f otel-collector
```

Comprobar que los servicios responden:

```bash
curl http://localhost:8000/health
curl http://localhost:8001/health
```

Resultado esperado:

```json
{"status":"ok","service":"servicio-pedidos"}
{"status":"ok","service":"servicio-pagos"}
```

> Las trazas tardan entre 10 y 20 segundos en ser consultables en Tempo
> (batching del Collector + cierre de bloque del ingester).

Abrir Grafana en <http://localhost:3000>:

- Usuario: `admin`
- Contrasena: `admin`

Los datasources **Tempo** y **Loki** se aprovisionan automaticamente; no hay que
configurar nada a mano.

---

## 4. Escenarios de prueba

Todos los escenarios se eligen con el campo `escenario` del cuerpo JSON:
`exitoso`, `latencia` o `error`.

### Escenario 1 - Operacion exitosa (HTTP 200, log INFO)

```bash
curl -X POST http://localhost:8000/pedidos \
  -H "Content-Type: application/json" \
  -d '{"cliente_id":"CLI-001","monto":149.99,"escenario":"exitoso","descripcion":"Compra de prueba"}'
```

En PowerShell (Windows):

```powershell
$body = @{ cliente_id = "CLI-001"; monto = 149.99; escenario = "exitoso"; descripcion = "Compra de prueba" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/pedidos -ContentType "application/json" -Body $body | ConvertTo-Json -Depth 5
```

Respuesta esperada (resumida):

```json
{
  "pedido_id": "PED-1A2B3C4D5E",
  "transaccion_id": "TXN-...",
  "estado": "CONFIRMADO",
  "escenario": "exitoso",
  "duracion_ms": 165.4,
  "mensaje": "Pedido creado y pago aprobado correctamente"
}
```

### Escenario 2 - Latencia alta (HTTP 200, log WARNING)

```bash
curl -X POST http://localhost:8000/pedidos \
  -H "Content-Type: application/json" \
  -d '{"cliente_id":"CLI-002","monto":89.50,"escenario":"latencia"}'
```

PowerShell:

```powershell
$body = @{ cliente_id = "CLI-002"; monto = 89.50; escenario = "latencia" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/pedidos -ContentType "application/json" -Body $body | ConvertTo-Json -Depth 5
```

El servicio de pagos espera entre **2.5 y 3.0 segundos**, registra
`latencia_alta_en_pagos` como `WARNING` y `servicio-pedidos` registra
`latencia_alta_en_pedido` tambien como `WARNING`.

Respuesta esperada (resumida):

```json
{
  "estado": "CONFIRMADO_CON_ADVERTENCIA",
  "duracion_ms": 2740.12,
  "advertencia": "La operacion supero el umbral de 2000 ms"
}
```

### Escenario 3 - Excepcion / error de negocio (HTTP 402, log ERROR)

```bash
curl -i -X POST http://localhost:8000/pedidos \
  -H "Content-Type: application/json" \
  -d '{"cliente_id":"CLI-003","monto":500.00,"escenario":"error"}'
```

PowerShell:

```powershell
$body = @{ cliente_id = "CLI-003"; monto = 500.00; escenario = "error" } | ConvertTo-Json
try {
  Invoke-RestMethod -Method Post -Uri http://localhost:8000/pedidos -ContentType "application/json" -Body $body
} catch {
  Write-Host "HTTP $($_.Exception.Response.StatusCode.value__)"
  Write-Host $_.ErrorDetails.Message
}
```

Respuesta esperada:

```json
{
  "detail": {
    "codigo": "PAGO_RECHAZADO",
    "mensaje": "Fondos insuficientes o tarjeta rechazada por la entidad bancaria",
    "pedido_id": "PED-...",
    "transaccion_id": "TXN-..."
  }
}
```

En este escenario:

- `servicio-pagos` lanza `PagoRechazadoError`, ejecuta `span.record_exception(exc)` y
  marca el span con `Status(StatusCode.ERROR)`.
- Se registra un log `ERROR` (`pago_fallido`) con el stack trace.
- `servicio-pedidos` captura el fallo, marca su span como `ERROR`, registra
  `pedido_rechazado` como `ERROR` y responde `HTTP 402`.

### Ejecutar los tres escenarios de golpe

Linux / macOS / Git Bash / WSL:

```bash
bash scripts/probar-escenarios.sh
```

Windows PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\probar-escenarios.ps1
```

---

## 5. Analisis en Grafana

### 5.1 Ver la cascada de trazas en Tempo

1. Abrir <http://localhost:3000> e iniciar sesion (`admin` / `admin`).
2. Ir a **Explore** (icono de brujula).
3. Seleccionar el datasource **Tempo**.
4. En **Query type** elegir **Search**.
5. En **Service Name** escribir `servicio-pedidos` (o `servicio-pagos`).
6. Pulsar **Run query**.
7. Abrir una traza reciente.

Se observa la cascada:

```text
POST /pedidos                 servicio-pedidos   ~165 ms / ~2.7 s
└── crear_pedido              servicio-pedidos
    ├── POST /pagos           servicio-pedidos (cliente HTTP saliente)
    │   └── POST /pagos       servicio-pagos (servidor)
    │       └── procesar_pago servicio-pagos
```

En el escenario de latencia se ve claramente que el cuello de botella esta en
`procesar_pago` (~2500-3000 ms) y no en el resto de la cadena.

Atributos disponibles en los spans: `pedido_id`, `cliente_id`, `monto`,
`transaccion_id`, `escenario`, `duracion_ms`, `umbral_ms`, `pago.estado`,
`degradacion`, `error.codigo`, entre otros.

### 5.2 Ir de una traza a sus logs (Tempo -> Loki)

1. Abrir una traza en Explore (Tempo).
2. Seleccionar el span `procesar_pago` o `crear_pedido`.
3. Pulsar el boton **Logs for this span** (o el icono de documento en la fila del span).
4. Grafana abre Loki con una consulta filtrada por `trace_id` y la ventana de tiempo
   del span.
5. Se ven las lineas JSON de ambos microservicios con el mismo `trace_id`.

La relacion se configura en `infra/grafana/provisioning/datasources/grafana-datasources.yaml`
mediante `tracesToLogsV2`.

### 5.3 Ir de un log a su traza (Loki -> Tempo)

1. En **Explore**, seleccionar el datasource **Loki**.
2. Ejecutar:

```logql
{service="servicio-pedidos"}
```

3. Expandir una linea: se ve el JSON con `trace_id`, `span_id`, `level` y contexto.
4. Pulsar el enlace **Ver traza en Tempo** del campo derivado `TraceID`.
5. Grafana abre la traza exacta en Tempo.

### 5.4 Consultas utiles

Logs solo de warnings:

```logql
{level="WARNING"}
```

Logs de error con contexto:

```logql
{level="ERROR"} | json
```

Pedidos confirmados:

```logql
{service="servicio-pedidos"} |= "pedido_confirmado"
```

Pagos con latencia:

```logql
{service="servicio-pagos"} |= "latencia_alta_en_pagos"
```

Todos los logs de una traza concreta (reemplazar el trace ID):

```logql
{service=~"servicio-.*"} |= "3f9c1a2b4d5e6f708192a3b4c5d6e7f8"
```

Trazas con error (TraceQL en Tempo):

```traceql
{ span.escenario = "error" }
```

Trazas del escenario de latencia:

```traceql
{ span.escenario = "latencia" }
```

Trazas mas lentas de pagos (TraceQL):

```traceql
{ resource.service.name = "servicio-pagos" && duration > 2s }
```

### 5.5 Que revisar en cada escenario

| Escenario | Traza (Tempo) | Logs (Loki) |
|---|---|---|
| Exitoso | Cascada completa, sin errores, < 1 s | `INFO pedido_confirmado` y `INFO pago_aprobado` |
| Latencia | `procesar_pago` de 2.5-3 s, atributo `degradacion=true` | `WARNING latencia_alta_en_pagos` y `WARNING latencia_alta_en_pedido` |
| Error | Span rojo, evento de excepcion, `status=ERROR` | `ERROR pago_fallido` y `ERROR pedido_rechazado` con `exception` |

---

## 6. Capturas para el repositorio

Guardar las imagenes en `docs/capturas/` con estos nombres y dejar las referencias ya
incluidas en este README (reemplazar los archivos por las capturas reales).

| Archivo | Contenido sugerido |
|---|---|
| `docs/capturas/01-arquitectura.png` | Diagrama de arquitectura del sistema |
| `docs/capturas/02-grafana-datasources.png` | Tempo y Loki aprovisionados en Grafana |
| `docs/capturas/03-tempo-cascada.png` | Cascada de spans del escenario exitoso |
| `docs/capturas/04-tempo-latencia.png` | Span `procesar_pago` con ~2.7 s |
| `docs/capturas/05-tempo-error.png` | Span en error con excepcion registrada |
| `docs/capturas/06-tempo-a-loki.png` | Boton "Logs for this span" mostrando logs |
| `docs/capturas/07-loki-info.png` | Log `INFO` en formato JSON |
| `docs/capturas/08-loki-warning.png` | Log `WARNING` de latencia |
| `docs/capturas/09-loki-error.png` | Log `ERROR` con stack trace |
| `docs/capturas/10-loki-a-tempo.png` | Enlace `TraceID` abriendo Tempo |
| `docs/capturas/11-swagger.png` | Swagger de `servicio-pedidos` |

### Donde insertar cada captura

```markdown
### Arquitectura
![Arquitectura](docs/capturas/01-arquitectura.png)

### Datasources aprovisionados
![Datasources](docs/capturas/02-grafana-datasources.png)

### Cascada exitosa en Tempo
![Cascada](docs/capturas/03-tempo-cascada.png)

### Cuello de botella de latencia
![Latencia](docs/capturas/04-tempo-latencia.png)

### Traza con excepcion
![Error en traza](docs/capturas/05-tempo-error.png)

### Correlacion Tempo -> Loki
![Tempo a Loki](docs/capturas/06-tempo-a-loki.png)

### Log INFO
![Log INFO](docs/capturas/07-loki-info.png)

### Log WARNING
![Log WARNING](docs/capturas/08-loki-warning.png)

### Log ERROR
![Log ERROR](docs/capturas/09-loki-error.png)

### Correlacion Loki -> Tempo
![Loki a Tempo](docs/capturas/10-loki-a-tempo.png)
```

> Nota: los archivos de imagen aun no existen; el repositorio debe subirse con las
> capturas tomadas durante la demostracion. La carpeta `docs/capturas/` ya esta creada.

---

## 7. Decisiones tecnicas

- **W3C Trace Context automatico:** `opentelemetry-instrumentation-httpx` inyecta
  `traceparent` en la llamada pedidos -> pagos y `opentelemetry-instrumentation-fastapi`
  lo extrae en el servidor. No se propaga nada a mano.
- **Logs JSON + Loki push directo:** cada servicio usa un `LokiPushHandler` con cola en
  memoria y un hilo dedicado. Si Loki cae, la aplicacion sigue respondiendo y los logs
  siguen saliendo por stdout (`docker compose logs`). Esto evita depender de Promtail y
  de rutas de Docker Desktop.
- **Correlacion bidireccional:** Loki tiene un campo derivado que extrae `trace_id` y
  enlaza a Tempo; Tempo tiene `tracesToLogsV2` para abrir Loki filtrado por traza.
- **Niveles de severidad reales:** `INFO` para flujo normal, `WARNING` para degradacion
  de latencia (umbral configurable `LATENCY_THRESHOLD_MS`) y `ERROR` para el escenario de
  excepcion y fallos de comunicacion.
- **Atributos de contexto:** `pedido_id`, `cliente_id`, `monto`, `transaccion_id`,
  `duracion_ms`, `escenario`, `umbral_ms`, `codigo_error`, `degradacion`.

---

## 8. Pruebas sin Docker (opcional)

Cada servicio se puede ejecutar por separado para desarrollo:

```bash
cd servicio-pagos
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8001
```

Para que las trazas y logs lleguen a la infraestructura levantada con Docker, definir:

```bash
export OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317
export LOKI_URL=http://localhost:3100
```

En PowerShell:

```powershell
$env:OTEL_EXPORTER_OTLP_ENDPOINT = "http://localhost:4317"
$env:LOKI_URL = "http://localhost:3100"
```

---

## 9. Solucion de problemas

**Los contenedores no arrancan por puertos ocupados**

```bash
docker compose down
netstat -ano | findstr :3000
```

Cambiar el puerto del host en `docker-compose.yml` (por ejemplo `"3001:3000"`).

**No aparecen trazas en Tempo**

- Esperar 15-30 segundos: el Collector agrupa spans y Tempo cierra bloques.
- Verificar que el Collector recibe datos:

```bash
docker compose logs --tail=50 otel-collector
```

- Verificar que Tempo esta arriba:

```bash
curl http://localhost:3200/ready
```

**No aparecen logs en Loki**

- Verificar los logs por stdout:

```bash
docker compose logs --tail=50 servicio-pedidos
```

- Probar Loki:

```bash
curl http://localhost:3100/ready
```

- Confirmar que el JSON contiene `"trace_id"` (necesario para la correlacion).

**Grafana no muestra los datasources**

```bash
docker compose logs grafana
docker compose restart grafana
```

**Limpiar todo y empezar de cero**

```bash
docker compose down -v
docker compose up -d --build
```

> `-v` elimina los volumenes de Tempo, Loki y Grafana. Usarlo solo si se quiere borrar
> el historial de trazas y logs.

---

## 10. Detener el entorno

```bash
docker compose down
```

Para eliminar tambien los datos almacenados:

```bash
docker compose down -v
```

---

## 11. Endpoints

| Metodo | URL | Descripcion |
|---|---|---|
| POST | `http://localhost:8000/pedidos` | Crea un pedido y orquesta el pago |
| GET | `http://localhost:8000/health` | Healthcheck de pedidos |
| GET | `http://localhost:8000/docs` | Swagger de pedidos |
| POST | `http://localhost:8001/pagos` | Procesa un pago (uso interno) |
| GET | `http://localhost:8001/health` | Healthcheck de pagos |
| GET | `http://localhost:8001/docs` | Swagger de pagos |

---

## 12. Tecnologias

- Python 3.11, FastAPI, Uvicorn, httpx, Pydantic
- OpenTelemetry SDK + instrumentacion FastAPI/httpx
- OpenTelemetry Collector Contrib 0.120.0
- Grafana Tempo 2.6.1, Grafana Loki 3.3.2, Grafana 11.4.0
- Docker y Docker Compose
