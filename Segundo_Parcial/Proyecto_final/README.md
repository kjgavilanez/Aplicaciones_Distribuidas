# NovaPay — Billetera Digital & Transferencias Bancarias

> Proyecto Final de **Aplicaciones Distribuidas**  
> Backend FastAPI con **Arquitectura en Capas / Clean Architecture Modular**, PostgreSQL transaccional, Keycloak y observabilidad completa (Loki + Prometheus + Tempo + Grafana), 100 % contenerizado.


---

## 1. Descripción del sistema

**NovaPay** es una billetera digital de demostración compuesta por un **frontend web** (HTML/CSS/JS puro servido con Nginx) y un **backend REST** (Python + FastAPI) estrictamente organizado en capas. Permite:

- Iniciar y cerrar sesión contra **Keycloak** (realm `fintech`, OIDC / Direct Access Grants).
- Consultar **saldo** e **historial** de movimientos.
- Realizar **transferencias internas** (sin comisión) e **interbancarias** (1.5 % + USD 0.50).
- Probar en vivo el **ROLLBACK** de PostgreSQL con `simular_fallo_destino`.
- Provocar errores de negocio y de seguridad (401 sin token) desde botones del panel.
- Observar la operación en **Grafana** (métricas, logs y trazas correlacionadas por `trace_id`).

El objetivo académico es evidenciar **SOLID**, **ACID**, **manejo global de excepciones**, **autenticación**, **observabilidad de los 3 pilares** y **Dockerización** en una exposición de 15 minutos.

---

## 2. Arquitectura

### 2.1 Vista de contenedores

```text
                         ┌────────────────────────────┐
                         │  Navegador (HTML/CSS/JS)   │
                         └─────────────┬──────────────┘
                     :3000             │              :8080 (OIDC)
              ┌────────────────────────▼───────┐    ┌──────────────────┐
              │ Frontend Nginx                │    │ Keycloak 26      │
              │  · sirve la SPA                │    │  · realm fintech  │
              │  · proxy /api -> backend:8000  │    │  · usuario1/2     │
              └───────────────┬───────────────┘    └────────┬─────────┘
                              │ JWT                         │ JWKS
              ┌───────────────▼─────────────────────────────▼─────────┐
              │ Backend FastAPI :8000                                  │
              │ presentation -> application -> domain                  │
              │        ▲                 │                             │
              │        └── infrastructure (SQLAlchemy, Keycloak, OTel) │
              └───────┬───────────────────────┬───────────────────────┘
                      │ SQL                   │ OTLP :4318 / logs / metrics
          ┌───────────▼──────────┐   ┌────────▼─────────────────────────┐
          │ PostgreSQL 16 :5432  │   │ OTel Collector ──► Tempo :3200  │
          │ volumen persistente  │   │ Loki :3100                      │
          │ CHECK saldo >= 0     │   │ Prometheus :9090 (scrape /metrics)│
          └──────────────────────┘   │ Grafana :3001 (3 datasources)    │
                                     └─────────────────────────────────┘
```

### 2.2 Arquitectura en capas del backend

```text
backend/app/
├── domain/            # Reglas de negocio puras (sin frameworks)
│   ├── entities.py        # Cuenta, Movimiento, ComandoTransferencia...
│   ├── exceptions.py      # SaldoInsuficienteError, MismaCuentaError...
│   ├── interfaces.py      # ILecturaCuenta, IEscrituraMovimiento...
│   ├── strategies.py      # EstrategiaTransferencia (OCP)
│   └── comprobantes.py    # ComprobanteTransaccion (LSP)
├── application/       # Casos de uso / orquestación
│   ├── transferencia_service.py
│   ├── consulta_service.py
│   └── validators.py
├── infrastructure/    # Detalles reemplazables
│   ├── database.py / models.py / seed.py
│   ├── repositories.py
│   ├── keycloak_client.py
│   ├── logging_config.py  # JSON + Loki
│   └── telemetry.py       # OpenTelemetry
└── presentation/      # Adaptador HTTP
    ├── schemas.py
    ├── dependencies.py    # Composition root (Depends)
    ├── exception_handlers.py
    ├── middleware.py
    └── routers/           # auth, cuentas, transferencias, salud
```

**Regla de dependencia:** `presentation → application → domain` y `infrastructure` implementa interfaces de `domain`. El dominio no importa FastAPI, SQLAlchemy ni Keycloak.

### 2.3 Estructura completa del repositorio

```text
Proyecto_final/
├── docker-compose.yml
├── .env.example
├── .gitignore
├── README.md
├── REQUISITOS_PROYECTO.md
├── GUIA_DEFENSA_15MIN.md
├── backend/
│   ├── Dockerfile
│   ├── .dockerignore
│   ├── requirements.txt
│   ├── pytest.ini
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── domain/
│   │   │   ├── entities.py
│   │   │   ├── exceptions.py
│   │   │   ├── interfaces.py
│   │   │   ├── strategies.py
│   │   │   └── comprobantes.py
│   │   ├── application/
│   │   │   ├── transferencia_service.py
│   │   │   ├── consulta_service.py
│   │   │   └── validators.py
│   │   ├── infrastructure/
│   │   │   ├── database.py
│   │   │   ├── models.py
│   │   │   ├── repositories.py
│   │   │   ├── seed.py
│   │   │   ├── keycloak_client.py
│   │   │   ├── logging_config.py
│   │   │   └── telemetry.py
│   │   └── presentation/
│   │       ├── schemas.py
│   │       ├── dependencies.py
│   │       ├── exception_handlers.py
│   │       ├── middleware.py
│   │       └── routers/
│   │           ├── auth.py
│   │           ├── cuentas.py
│   │           ├── transferencias.py
│   │           └── salud.py
│   └── tests/
│       └── test_domain.py
├── frontend/
│   ├── Dockerfile
│   ├── nginx.conf
│   └── public/
│       ├── index.html
│       ├── css/styles.css
│       └── js/app.js
├── keycloak/
│   └── realm-export.json
├── observability/
│   ├── otel-collector-config.yaml
│   ├── tempo/tempo.yaml
│   ├── loki/loki-config.yaml
│   ├── prometheus/prometheus.yml
│   └── grafana/
│       ├── provisioning/
│       │   ├── datasources/datasources.yaml
│       │   └── dashboards/dashboards.yaml
│       └── dashboards/fintech.json
└── docs/
    └── capturas/README.md
```

---

## 3. Stack tecnológico

| Componente | Tecnología | Puerto host | Rol |
| --- | --- | --- | --- |
| Frontend | Nginx 1.27 + HTML/CSS/JS | `3000` | Panel de usuario y proxy `/api` |
| Backend | Python 3.12 + FastAPI | `8000` | API REST por capas |
| Base de datos | PostgreSQL 16 | `5433` → `5432` | Persistencia ACID con volumen |
| Identidad | Keycloak 26 | `8080` | Emisión y firma de JWT |
| Métricas | Prometheus 2.53 | `9090` | Scrape de `/metrics` |
| Logs | Grafana Loki 3.0 | `3100` | Almacenamiento de logs JSON |
| Trazas | Grafana Tempo 2.4 | `3200` | Almacenamiento de trazas OTLP |
| Colector | OTel Collector Contrib | `4317/4318` | Pipeline OTLP → Tempo |
| Visualización | Grafana 11.1 | `3001` | Dashboard y correlación |

---

## 4. Funcionalidades

- [x] Login OIDC contra Keycloak (password grant para la demo).
- [x] Refresh silencioso del token en el frontend.
- [x] Logout local + invalidación del refresh token en Keycloak.
- [x] Consulta de saldo y titular.
- [x] Historial de movimientos con saldo resultante.
- [x] Transferencia interna sin comisión.
- [x] Transferencia interbancaria con comisión (patrón Strategy).
- [x] Comprobante digital o contable (jerarquía LSP).
- [x] Simulación de fallo para demostrar `ROLLBACK`.
- [x] Respuestas JSON uniformes y `trace_id` en cada error.
- [x] Botón “Probar sin token” → `401 Unauthorized`.
- [x] Métricas Prometheus en `/metrics`.
- [x] Logs JSON a stdout y Loki.
- [x] Trazas OTLP automáticas + span de negocio manual.
- [x] Dashboard de Grafana aprovisionado automáticamente.
- [x] Volumen persistente `novapay_postgres_data`.

---

## 5. Requisitos funcionales (resumen)

| ID | Requisito | Estado |
| --- | --- | --- |
| RF-01 | Autenticarse con usuario1 / usuario2 desde el frontend | ✅ |
| RF-02 | Consultar saldo y número de cuenta autenticado | ✅ |
| RF-03 | Consultar historial de movimientos | ✅ |
| RF-04 | Transferir a otra cuenta con monto > 0 | ✅ |
| RF-05 | Cobrar comisión según tipo de transferencia | ✅ |
| RF-06 | Emitir comprobante digital o contable | ✅ |
| RF-07 | Simular fallo de destino y demostrar ROLLBACK | ✅ |
| RF-08 | Rechazar peticiones sin token con 401 | ✅ |
| RF-09 | Rechazar saldo insuficiente, misma cuenta y monto inválido | ✅ |
| RF-10 | Persistir datos tras reiniciar PostgreSQL | ✅ |
| RF-11 | Exponer métricas, logs y trazas | ✅ |
| RF-12 | Levantar todo con un solo `docker compose up` | ✅ |

La matriz detallada está en [`REQUISITOS_PROYECTO.md`](REQUISITOS_PROYECTO.md).

---

## 6. Credenciales y datos de prueba

| Usuario | Contraseña | Titular | Cuenta | Saldo inicial |
| --- | --- | --- | --- | --- |
| `usuario1` | `Password123!` | Ana Torres | `ESPE-0001` | USD 1,000.00 |
| `usuario2` | `Password123!` | Luis Vega | `ESPE-0002` | USD 750.00 |
| `admin` (Keycloak) | `admin` | Administrador consola | — | — |
| `admin` (Grafana) | `admin` | Administrador Grafana | — | — |

> Las cuentas se siembran automáticamente en PostgreSQL la primera vez que arranca el backend. Los usuarios y el cliente OIDC se importan desde `keycloak/realm-export.json`.

---

## 7. Puesta en marcha paso a paso

### 7.1 Prerrequisitos

- Docker Desktop / Docker Engine con **Docker Compose v2**.
- Puertos libres: `3000`, `3001`, `5433`, `8000`, `8080`, `9090`, `3100`, `3200`, `4317`, `4318`.
- ~4 GB de RAM disponibles (el stack completo usa Keycloak, Grafana y 4 servicios de observabilidad).

### 7.2 Levantar el stack

```bash
# 1) Clonar el repositorio y entrar a la carpeta
cd Proyecto_final

# 2) (Opcional) copiar variables de entorno
cp .env.example .env

# 3) Construir y levantar todos los servicios
docker compose up -d --build

# 4) Verificar el estado (db/backend/frontend deben estar healthy)
docker compose ps

# 5) Seguir logs del backend en JSON
docker compose logs -f backend
```

La primera construcción tarda unos minutos. Keycloak importa el realm automáticamente; el backend espera a que PostgreSQL esté saludable y siembra las cuentas.

### 7.3 URLs

| Servicio | URL | Notas |
| --- | --- | --- |
| Frontend | http://localhost:3000 | Panel NovaPay |
| API Docs (Swagger) | http://localhost:8000/docs | Probar endpoints con Bearer token |
| API health | http://localhost:8000/health | Incluye chequeo de PostgreSQL |
| API metrics | http://localhost:8000/metrics | Formato Prometheus |
| Keycloak | http://localhost:8080 | Consola admin: `admin/admin` |
| Grafana | http://localhost:3001 | `admin/admin` · dashboard **NovaPay \| Observabilidad** |
| Prometheus | http://localhost:9090 | Targets y consultas PromQL |
| Loki | http://localhost:3100 | API de logs |
| Tempo | http://localhost:3200 | API de trazas |

> **Frontend en otra IP/host:** abre `http://<IP>:3000/?kc=http://<IP>:8080`. El parámetro `kc` permite apuntar a otro Keycloak y queda guardado en el navegador. Si cambias el puerto de Keycloak, ajusta también `KEYCLOAK_ISSUER` en `docker-compose.yml` (el issuer debe coincidir exactamente con el token).

### 7.4 Apagar / reiniciar

```bash
docker compose stop            # detiene sin borrar
docker compose up -d           # vuelve a levantar
docker compose down            # elimina contenedores (conserva volúmenes)
docker compose down -v         # ⚠️ elimina también datos persistidos
```

---

## 8. Demostración funcional

### 8.1 Flujo en el frontend

1. Abre http://localhost:3000.
2. Clic en la tarjeta **usuario1** para autocompletar credenciales y pulsa **Entrar**.
3. Observa saldo (`$1,000.00`), cuenta `ESPE-0001` e historial.
4. Realiza una transferencia de `100.00` a `ESPE-0002`:
   - Interna → comisión `$0.00`, total `$100.00`.
   - Interbancaria → comisión `$2.00` (1.5 % + $0.50), total `$102.00`.
5. Verifica el comprobante en la **Consola de API** (folio, comisión, saldo resultante).
6. Activa **“Simular fallo en cuenta destino”** y transfiere:
   - La API responde `500 FALLO_TRANSACCION_SIMULADO`.
   - El panel refresca el saldo y muestra **“ROLLBACK confirmado ✅”**: el saldo no cambió.
7. Pulsa **“Probar sin token (401)”**: la API responde `401` con `trace_id`.
8. Cierra sesión y repite con `usuario2` para comprobar el crédito.

### 8.2 Prueba ACID por consola (opcional)

```bash
# Token de usuario1
TOKEN=$(curl -s -X POST http://localhost:8080/realms/fintech/protocol/openid-connect/token \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "grant_type=password" \
  -d "client_id=fintech-frontend" \
  -d "username=usuario1" \
  -d "password=Password123!" | jq -r .access_token)

# Saldo antes
docker compose exec db psql -U fintech -d fintech -c \
  "SELECT numero_cuenta, saldo FROM cuentas ORDER BY id;"

# Transferencia exitosa
curl -X POST "http://localhost:8000/api/v1/transferencias?tipo_transferencia=INTERNA" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"cuenta_destino":"ESPE-0002","monto":"25.00","descripcion":"Demo exitosa"}'

# Fallo simulado: el backend responde 500 y PostgreSQL hace ROLLBACK
curl -i -X POST "http://localhost:8000/api/v1/transferencias?tipo_transferencia=INTERNA" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"cuenta_destino":"ESPE-0002","monto":"25.00","simular_fallo_destino":true}'

# Saldo después: idéntico al inicial
docker compose exec db psql -U fintech -d fintech -c \
  "SELECT numero_cuenta, saldo FROM cuentas ORDER BY id;"
```

En **PowerShell**:

```powershell
$body = @{
  grant_type = "password"; client_id = "fintech-frontend"
  username = "usuario1"; password = "Password123!"
}
$token = (Invoke-RestMethod -Method Post `
  -Uri "http://localhost:8080/realms/fintech/protocol/openid-connect/token" `
  -Body $body).access_token

Invoke-RestMethod -Method Post `
  -Uri "http://localhost:8000/api/v1/transferencias?tipo_transferencia=INTERBANCARIA" `
  -Headers @{ Authorization = "Bearer $token" } `
  -ContentType "application/json" `
  -Body '{"cuenta_destino":"ESPE-0002","monto":"100.00","descripcion":"Demo"}'
```

### 8.3 Durabilidad (volumen persistente)

```bash
# 1) Anota los saldos actuales
docker compose exec db psql -U fintech -d fintech -c "SELECT numero_cuenta, saldo FROM cuentas;"

# 2) Reinicia SOLO PostgreSQL
docker compose restart db

# 3) Espera el healthcheck y consulta de nuevo: los datos siguen intactos
docker compose exec db psql -U fintech -d fintech -c "SELECT numero_cuenta, saldo FROM cuentas;"
```

El volumen nombrado es `novapay_postgres_data` (`docker volume ls`).

---

## 9. Principios SOLID aplicados

| Principio | Dónde se evidencia | Qué demuestra |
| --- | --- | --- |
| **S** — Single Responsibility | `routers/`, `application/*_service.py`, `infrastructure/repositories.py`, `application/validators.py` | Routers traducen HTTP; servicios orquestan; repositorios persisten; validador aplica reglas. |
| **O** — Open/Closed | `domain/strategies.py` | `TransferenciaInterna` y `TransferenciaInterbancaria`; agregar una nueva estrategia no modifica `TransferenciaService`. |
| **L** — Liskov | `domain/comprobantes.py` | `ComprobanteDigital` y `ComprobanteContable` sustituyen a `ComprobanteTransaccion` sin alterar el flujo. |
| **I** — Interface Segregation | `domain/interfaces.py` | `ILecturaCuenta`, `ILecturaMovimiento`, `IEscrituraMovimiento`; `ConsultaService` no ve escritura. |
| **D** — Dependency Inversion | `presentation/dependencies.py` | `TransferenciaService` recibe `ILecturaCuenta`, `IEscrituraMovimiento`, `EstrategiaTransferencia` por `Depends()`. |

Busca las marcas `# [SOLID - X]` en el código fuente.

### Extender una nueva comisión (ejemplo OCP)

```python
class TransferenciaInternacional(EstrategiaTransferencia):
    tipo = TipoTransferencia.INTERNACIONAL
    nombre = "Transferencia internacional"

    def calcular_comision(self, monto: Decimal) -> Decimal:
        return cuantizar(Decimal(monto) * Decimal("0.03") + Decimal("5.00"))

CATALOGO_ESTRATEGIAS[TipoTransferencia.INTERNACIONAL] = TransferenciaInternacional
```

`TransferenciaService` no cambia. Solo se agrega el valor al enum y la entrada al catálogo.

---

## 10. Propiedades ACID demostrables

| Propiedad | Implementación | Evidencia en vivo |
| --- | --- | --- |
| **Atomicidad** | `with self._escritura.transaccion()` → `with sesion.begin()` en `repositories.py`; débito, movimientos y crédito en un solo bloque | `simular_fallo_destino: true` → 500 y saldo intacto |
| **Consistencia** | `CHECK (saldo >= 0)` en `models.py`, `CHECK (monto > 0)`, `gt=0` / `decimal_places=2` en Pydantic y validador de negocio | Monto negativo → 422; saldo insuficiente → 400; nunca saldo negativo |
| **Aislamiento** | `SELECT ... FOR UPDATE` con `.with_for_update().order_by(CuentaModel.id)` | Transferencias simultáneas A→B y B→A sin deadlocks ni doble gasto |
| **Durabilidad** | Volumen `novapay_postgres_data` | `docker compose restart db` y los saldos permanecen |

### Detalle de la atomicidad

```python
with self._escritura.transaccion():          # BEGIN
    bloqueadas = self._escritura.bloquear_cuentas([origen.id, destino.id])
    self._escritura.actualizar_saldo(origen.id, saldo_origen_final)   # UPDATE
    self._escritura.registrar_movimiento(...)                         # INSERT
    if comando.simular_fallo_destino:
        raise FalloTransaccionError(...)                              # ROLLBACK
    self._escritura.actualizar_saldo(destino.id, saldo_destino_final) # UPDATE
    self._escritura.registrar_movimiento(...)                         # INSERT
# COMMIT solo si no hubo excepción
```

### Restricciones en PostgreSQL

```bash
docker compose exec db psql -U fintech -d fintech -c "\d cuentas"
docker compose exec db psql -U fintech -d fintech -c "\d movimientos"
```

Debes ver `ck_cuenta_saldo_no_negativo` y `ck_movimiento_monto_positivo`.

---

## 11. Manejo de excepciones

Todas las excepciones de negocio heredan de `ErrorDominio` y se traducen en `presentation/exception_handlers.py` a un JSON uniforme:

```json
{
  "error": "SALDO_INSUFICIENTE",
  "mensaje": "Saldo disponible 10.00 USD; se requiere 25.00 USD.",
  "trace_id": "4f9c1e7b8a2d4c6f9b1a3e5d7c9b2a4f"
}
```

| Excepción | HTTP | Cuándo |
| --- | --- | --- |
| `SaldoInsuficienteError` | 400 | Monto + comisión > saldo |
| `CuentaNoEncontradaError` | 404 | Cuenta destino inexistente |
| `MismaCuentaError` | 422 | Origen = destino |
| `MontoInvalidoError` | 422 | ≤ 0 o > 2 decimales |
| `MonedaIncompatibleError` | 400 | Monedas distintas |
| `FalloTransaccionError` | 500 | Fallo simulado de destino |
| `TokenInvalidoError` | 401 | Sin token / token inválido |
| `IntegrityError` (SQLAlchemy) | 409 | Violación de restricción |
| Excepción no controlada | 500 | Error inesperado con `trace_id` |

---

## 12. Observabilidad: los 3 pilares

### 12.1 Logs → Loki

- `logging_config.py` emite **JSON** a stdout y a `http://loki:3100` mediante un handler asíncrono.
- Campos: `timestamp`, `level`, `logger`, `service`, `environment`, `message`, `trace_id`, `span_id`, `method`, `path`, `status_code`, `duration_ms`.
- Consulta en Grafana → Explore → Loki:

```logql
{service="fintech-backend"}
{service="fintech-backend", level="ERROR"}
{service="fintech-backend"} |= "transferencia"
```

- El campo `trace_id` es un enlace derivado que abre la traza en Tempo.

### 12.2 Métricas → Prometheus

- `prometheus-fastapi-instrumentator` expone `/metrics`.
- Prometheus scrapea `backend:8000` cada 5 s.
- Consultas útiles:

```promql
sum(rate(http_requests_total[1m])) by (handler)
histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[5m])) by (le))
sum(increase(http_requests_total{status=~"5.."}[5m]))
```

### 12.3 Trazas → Tempo

- OpenTelemetry instrumenta FastAPI y SQLAlchemy; el router agrega el span de negocio **`transferencia.ejecutar`** con atributos de monto, folio y fallo simulado.
- Pipeline: backend → OTLP/HTTP `:4318` → Collector → Tempo `:3200`.
- En Grafana → Explore → Tempo, busca:

```traceql
{ resource.service.name = "fintech-backend" }
```

- Abre una traza y verás la jerarquía HTTP → `transferencia.ejecutar` → consultas SQL. En una transferencia fallida, el span queda en estado `ERROR` con el evento de excepción.

### 12.4 Dashboard

Grafana queda aprovisionado con los datasources y el dashboard **NovaPay | Observabilidad** (`/d/fintech-obs`):

- Transferencias por hora, errores 5xx, latencia p95, peticiones/minuto.
- Tráfico y latencia por endpoint.
- Logs de Loki con enlace a trazas.
- Lista de trazas de Tempo.

---

## 13. Autenticación con Keycloak

1. El frontend pide el token a:
   `POST http://localhost:8080/realms/fintech/protocol/openid-connect/token`
   con `grant_type=password`, `client_id=fintech-frontend`.
2. El backend recibe `Authorization: Bearer <JWT>`.
3. `KeycloakTokenValidator` descarga el **JWKS** (`/protocol/openid-connect/certs`) y valida:
   - firma RS256,
   - `exp`,
   - `iss = http://localhost:8080/realms/fintech`,
   - `aud` contiene `fintech-api` (mapper de audiencia del realm).
4. El username (`preferred_username`) se usa para resolver la cuenta en PostgreSQL.
5. Sin token o con token inválido → `401` y log con `trace_id`.

> Para producción se recomienda Authorization Code + PKCE en lugar de password grant. Se usa direct grant para simplificar la demostración de 15 minutos.

---

## 14. Endpoints principales

| Método | Ruta | Auth | Descripción |
| --- | --- | --- | --- |
| `GET` | `/health` | No | Salud de API + PostgreSQL |
| `GET` | `/metrics` | No | Métricas Prometheus |
| `GET` | `/api/v1/auth/me` | Bearer | Perfil + cuenta del usuario |
| `GET` | `/api/v1/cuentas/mi-cuenta` | Bearer | Saldo y datos de cuenta |
| `GET` | `/api/v1/cuentas/mi-cuenta/movimientos?limite=25` | Bearer | Historial |
| `POST` | `/api/v1/transferencias?tipo_transferencia=INTERNA` | Bearer | Transferir (interna/interbancaria) |
| `POST` | `/api/v1/transferencias?formato_comprobante=contable` | Bearer | Transferir con comprobante contable |

Parámetros de query de transferencia:

- `tipo_transferencia`: `INTERNA` (default) o `INTERBANCARIA`.
- `formato_comprobante`: `digital` (default) o `contable`.

Ejemplo de respuesta exitosa:

```json
{
  "folio": "TRX-8A1B2C3D4E",
  "referencia": "5d1b...e9",
  "fecha": "2026-12-13T15:04:05.123456Z",
  "tipo_transferencia": "INTERBANCARIA",
  "formato": "digital",
  "estado": "COMPLETADO",
  "cuenta_origen": { "numero_cuenta": "ESPE-0001", "titular": "Ana Torres" },
  "cuenta_destino": { "numero_cuenta": "ESPE-0002", "titular": "Luis Vega" },
  "monto": "100.00",
  "comision": "2.00",
  "total_debitado": "102.00",
  "moneda": "USD",
  "saldo_origen_resultante": "898.00",
  "descripcion": "Demo",
  "asientos": []
}
```

---

## 15. Pruebas

```bash
# Pruebas unitarias del dominio (Strategy, LSP, validador)
docker compose exec backend pytest

# Logs del backend (JSON)
docker compose logs backend --tail=50

# ¿Loki está recibiendo logs?
curl "http://localhost:3100/loki/api/v1/label/service/values"
```

Las pruebas no requieren base de datos: validan que el dominio y las estrategias funcionan aislados de la infraestructura.

---

## 16. Capturas de pantalla

> Reemplaza los archivos en `docs/capturas/` y verifica que se visualicen.

### Login
![Login](docs/capturas/01-login.png)

### Dashboard
![Dashboard](docs/capturas/02-dashboard.png)

### Transferencia exitosa
![Transferencia](docs/capturas/03-transferencia.png)

### ROLLBACK demostrado
![Rollback](docs/capturas/04-rollback.png)

### 401 sin token
![401](docs/capturas/05-401.png)

### Dashboard de Grafana
![Grafana](docs/capturas/06-grafana-dashboard.png)

### Logs con trace_id
![Loki](docs/capturas/07-grafana-logs.png)

### Traza distribuida
![Tempo](docs/capturas/08-grafana-traces.png)

---

## 17. Solución de problemas

| Síntoma | Causa probable | Solución |
| --- | --- | --- |
| `401` al hacer login | Keycloak aún arrancando o realm no importado | `docker compose logs keycloak`; espera a `Listening on: http://0.0.0.0:8080` |
| Login responde `unauthorized_client` | Direct Access Grants deshabilitado | Verifica `"directAccessGrantsEnabled": true` en `keycloak/realm-export.json` |
| Backend responde 401 con token válido | `iss`/`aud` no coinciden | Revisa `KEYCLOAK_ISSUER`, `KEYCLOAK_AUDIENCE` y que Keycloak se abra en `localhost:8080` |
| `502 Bad Gateway` en `/api` | Backend aún iniciando | `docker compose ps` y `docker compose logs -f backend` |
| Grafana sin datos | Aún no hay tráfico o datasource arrancando | Genera requests y espera 5–10 s; revisa **Connections → Data sources → Test** |
| Cambié de puerto 3000 | Keycloak/redirect y CORS | Usa `?kc=http://localhost:8080` y ajusta variables si cambias Keycloak |
| Puerto ocupado | Otro servicio local usa el puerto | Cambia el mapeo en `docker-compose.yml` o detén el otro proyecto (`docker compose -p autenticacion stop`) |
| Keycloak/API de otro proyecto en 8080/8000 | Hay un stack anterior ejecutándose | `docker ps` para identificar; detén ese proyecto antes de la demo o usa un override de puertos |
| Reiniciar todo limpio | Datos de demo corruptos | `docker compose down -v && docker compose up -d --build` |

### Comandos de diagnóstico rápido

```bash
docker compose ps
docker compose logs --tail=100 db backend keycloak
docker compose exec db psql -U fintech -d fintech -c "SELECT * FROM cuentas;"
docker compose exec backend python -c "import app.main; print('imports ok')"
```

---

## 18. Decisiones arquitectónicas

| Decisión | Justificación |
| --- | --- |
| Dominio sin frameworks | Permite probar reglas sin Docker/BD y protege el negocio de cambios tecnológicos. |
| Protocolos en lugar de herencia para repositorios | Desacopla y facilita dobles de prueba; ISP explícito. |
| Composición en `dependencies.py` | Un único punto de ensamblado; los routers no conocen implementaciones. |
| `SessionLocal` por operación de lectura y transacción explícita en escritura | Evita transacciones implícitas abiertas y garantiza el bloque ACID. |
| Estrategias y comprobantes como objetos inyectados | Cumple OCP/LSP y permite cambiar comportamiento por query sin tocar el servicio. |
| Validación en tres niveles | Formato (Pydantic) + negocio (validador) + integridad (PostgreSQL). |
| Logs propios en vez de librería externa | Control total del JSON, `trace_id` y envío no bloqueante a Loki. |
| Keycloak con import automático | Reproducibilidad: un `docker compose up` deja usuarios y cliente listos. |

---

## 19. Autoría

- **Estudiante:** _[Nombre del estudiante]_
- **Asignatura:** Aplicaciones Distribuidas
- **Docente:** _[Nombre del docente]_
- **Periodo:** Séptimo Semestre — Segundo Parcial
- **Repositorio:** _[URL de GitHub]_

---

## 20. Licencia

Proyecto académico de uso educativo. Puedes reutilizarlo citando la fuente.
