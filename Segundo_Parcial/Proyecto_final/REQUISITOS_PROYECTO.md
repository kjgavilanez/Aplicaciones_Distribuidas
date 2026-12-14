# Requisitos y Checklist de Evaluación — NovaPay

**Proyecto:** Sistema de Transferencias Bancarias y Billetera Digital (Fintech)  
**Asignatura:** Aplicaciones Distribuidas  
**Entregable:** Frontend + Backend + Docker Compose + Observabilidad + Documentación  
**Demostración:** 15 minutos en vivo

> Usa este documento como lista de verificación antes de entregar y como matriz de evidencia durante la defensa. Cada requisito incluye **dónde está implementado** y **cómo demostrarlo**.

---

## 1. Verificación rápida (smoke test de 3 minutos)

```bash
docker compose up -d --build
docker compose ps
curl -s http://localhost:8000/health
curl -s -o /dev/null -w "%{http_code}" http://localhost:3000
curl -s -o /dev/null -w "%{http_code}" http://localhost:8080/realms/fintech
```

Resultado esperado:

- `db`, `backend`, `frontend` en estado `healthy`.
- `/health` → `{"status":"ok","database":"ok",...}`.
- Frontend → `200`.
- Realm de Keycloak → `200`.

Checklist mínimo:

- [ ] `docker compose config --quiet` sin errores.
- [ ] `docker compose up -d --build` termina sin contenedores en restart loop.
- [ ] Login `usuario1 / Password123!` funciona.
- [ ] Transferencia interna descuenta y acredita.
- [ ] `simular_fallo_destino` devuelve 500 y **no** modifica saldos.
- [ ] Sin token → `401`.
- [ ] Grafana muestra métricas, logs y trazas.

---

## 2. Requisitos funcionales

| ID | Requisito | Implementación | Evidencia / prueba | Estado |
| --- | --- | --- | --- | --- |
| RF-01 | Login con Keycloak desde el frontend | `frontend/public/js/app.js` → `loginKeycloak()`; `keycloak/realm-export.json` | Entrar con `usuario1 / Password123!` | ✅ |
| RF-02 | Logout y limpieza de sesión | `cerrarSesion()` + endpoint logout de Keycloak | Botón “Cerrar sesión” | ✅ |
| RF-03 | Consultar saldo | `GET /api/v1/cuentas/mi-cuenta`; `ConsultaService` | Tarjeta “Saldo disponible” | ✅ |
| RF-04 | Consultar historial | `GET /api/v1/cuentas/mi-cuenta/movimientos` | Tabla de movimientos | ✅ |
| RF-05 | Transferencia entre cuentas | `TransferenciaService.transferir()` | Formulario “Nueva transferencia” | ✅ |
| RF-06 | Comisión por tipo | `domain/strategies.py` | Selector interna/interbancaria y preview | ✅ |
| RF-07 | Comprobante digital/contable | `domain/comprobantes.py` | Query `formato_comprobante=contable` | ✅ |
| RF-08 | Simular fallo de destino | `simular_fallo_destino` en el request | Checkbox + toast de ROLLBACK | ✅ |
| RF-09 | Petición sin token | `get_current_user` → `TokenInvalidoError` | Botón “Probar sin token (401)” | ✅ |
| RF-10 | Saldo insuficiente | `ValidadorTransferencia.validar_saldo` | Transferir más del saldo → 400 | ✅ |
| RF-11 | Misma cuenta | `validar_solicitud` → `MismaCuentaError` | Destino `ESPE-0001` con usuario1 → 422 | ✅ |
| RF-12 | Monto inválido | Pydantic `gt=0`, `decimal_places=2` + validador | Monto `0`, `-5` o `1.001` → 422 | ✅ |
| RF-13 | Cuenta inexistente | `CuentaNoEncontradaError` | Destino `NO-EXISTE` → 404 | ✅ |
| RF-14 | Persistencia tras reinicio | Volumen `novapay_postgres_data` | `docker compose restart db` + consulta | ✅ |
| RF-15 | Dashboard de observabilidad | Grafana provisioning + `fintech.json` | http://localhost:3001 | ✅ |

---

## 3. Requisitos no funcionales

| ID | Requisito | Criterio de aceptación | Evidencia | Estado |
| --- | --- | --- | --- | --- |
| RNF-01 | Contenerización total | Todos los servicios en `docker-compose.yml` | `docker compose ps` | ✅ |
| RNF-02 | Un solo comando de arranque | `docker compose up -d --build` | README §7 | ✅ |
| RNF-03 | Aislamiento de red | Servicios se comunican por nombres DNS internos (`db`, `keycloak`, `loki`...) | Compose | ✅ |
| RNF-04 | Persistencia | Volumen nombrado para PostgreSQL | `docker volume ls` | ✅ |
| RNF-05 | Reproducibilidad | Imágenes y dependencias con versión fija | `requirements.txt`, Compose | ✅ |
| RNF-06 | Seguridad de identidad | JWT firmado RS256, validación de `iss` y `aud` | `keycloak_client.py` | ✅ |
| RNF-07 | No filtrar secretos en logs | Logs no incluyen password ni tokens | Revisar salida de Loki/stdout | ✅ |
| RNF-08 | Respuestas de error claras | JSON uniforme con `error`, `mensaje`, `trace_id` | `exception_handlers.py` | ✅ |
| RNF-09 | Correlación de observabilidad | `trace_id` en logs, errors y spans | Grafana / Loki / Tempo | ✅ |
| RNF-10 | Usabilidad de demo | Botones de error/seguridad visibles en < 2 clics | Frontend | ✅ |
| RNF-11 | Portabilidad | Solo requiere Docker + navegador | README | ✅ |
| RNF-12 | Documentación | README, requisitos y guion de defensa | `.md` raíz | ✅ |

---

## 4. SOLID — Checklist detallado

Busca las anotaciones `# [SOLID - X]` en el código.

### 4.1 S — Single Responsibility Principle

| Componente | Responsabilidad única | Archivo |
| --- | --- | --- |
| Router de cuentas | Traducir HTTP ↔ caso de uso de consulta | `presentation/routers/cuentas.py` |
| Router de transferencias | Validar contrato HTTP y abrir span de negocio | `presentation/routers/transferencias.py` |
| `TransferenciaService` | Orquestar el caso de uso | `application/transferencia_service.py` |
| `ConsultaService` | Consultas de solo lectura | `application/consulta_service.py` |
| `ValidadorTransferencia` | Reglas de negocio de validez | `application/validators.py` |
| Repositorios | Persistencia y transacción | `infrastructure/repositories.py` |
| Estrategias | Cálculo de comisión | `domain/strategies.py` |
| Comprobantes | Emisión del documento | `domain/comprobantes.py` |
| Manejadores de error | Traducción de excepción a HTTP | `presentation/exception_handlers.py` |

- [ ] Un router no contiene SQL.
- [ ] Un repositorio no calcula comisiones.
- [ ] El validador no conoce HTTP.
- [ ] El servicio no importa SQLAlchemy/FastAPI.

### 4.2 O — Open/Closed Principle

- [ ] `EstrategiaTransferencia` es una clase abstracta (`ABC`).
- [ ] `TransferenciaInterna` → comisión `0.00`.
- [ ] `TransferenciaInterbancaria` → `1.5 % + 0.50`.
- [ ] `TransferenciaService` no tiene `if tipo == "INTERNA"`.
- [ ] El catálogo `CATALOGO_ESTRATEGIAS` registra implementaciones.
- [ ] Agregar una estrategia nueva no modifica el servicio.

**Verificación en defensa:** abrir `strategies.py` y `transferencia_service.py` lado a lado; mostrar que el servicio solo llama `self._estrategia.calcular_comision(...)`.

### 4.3 L — Liskov Substitution Principle

- [ ] `ComprobanteTransaccion` define `emitir()` y `_componer()`.
- [ ] `ComprobanteDigital` y `ComprobanteContable` devuelven el mismo contrato base.
- [ ] Cambiar `formato_comprobante=digital|contable` no rompe el flujo.
- [ ] Prueba `test_comprobantes_son_intercambiables_lsp` pasa.

**Verificación:** `docker compose exec backend pytest -q tests/test_domain.py::test_comprobantes_son_intercambiables_lsp`.

### 4.4 I — Interface Segregation Principle

- [ ] `ILecturaCuenta` solo tiene lecturas de cuenta.
- [ ] `ILecturaMovimiento` solo lectura de movimientos.
- [ ] `IEscrituraMovimiento` solo transacción, bloqueo y escritura.
- [ ] `ConsultaService` depende únicamente de interfaces de lectura.
- [ ] `TransferenciaService` no usa métodos que no necesita.

**Verificación:** abrir `interfaces.py` y `consulta_service.py`.

### 4.5 D — Dependency Inversion Principle

- [ ] `TransferenciaService.__init__` recibe abstracciones, no clases concretas.
- [ ] `presentation/dependencies.py` inyecta con `Depends()`.
- [ ] Ni el dominio ni la aplicación importan `infrastructure`.
- [ ] La implementación de Keycloak está detrás de `IValidadorToken` (estructural).

**Verificación:**

```bash
docker compose exec backend python -c "import ast,sys; print('ok')"
grep -R "from app.infrastructure" backend/app/domain backend/app/application || echo "Dominio/aplicación limpios"
```

> Nota: el grep debe ejecutarse desde la raíz del repo. Si usas PowerShell, ejecuta `Select-String -Path backend/app/domain/*.py,backend/app/application/*.py -Pattern "app.infrastructure"` y espera sin resultados.

---

## 5. ACID — Checklist demostrable en vivo

### 5.1 Atomicidad

- [ ] La transferencia está dentro de `with self._escritura.transaccion():`.
- [ ] `transaccion()` usa `with sesion.begin():` (BEGIN/COMMIT/ROLLBACK).
- [ ] El débito y el movimiento del origen se ejecutan antes del fallo simulado.
- [ ] `simular_fallo_destino=True` lanza `FalloTransaccionError` después del débito.
- [ ] La API responde 500.
- [ ] El saldo de la cuenta origen queda **exactamente igual**.
- [ ] El historial no muestra movimientos parciales.

**Comando de evidencia:**

```bash
docker compose exec db psql -U fintech -d fintech -c "SELECT numero_cuenta, saldo FROM cuentas ORDER BY id;"
```

### 5.2 Consistencia

- [ ] `CHECK (saldo >= 0)` en `cuentas`.
- [ ] `CHECK (monto > 0)` en `movimientos`.
- [ ] `monto: Decimal = Field(gt=0, max_digits=14, decimal_places=2)`.
- [ ] `ValidadorTransferencia` valida monto, moneda y saldo.
- [ ] No se puede dejar saldo negativo ni por concurrencia.

**Comando:**

```bash
docker compose exec db psql -U fintech -d fintech -c "\d cuentas"
```

### 5.3 Aislamiento

- [ ] `bloquear_cuentas` usa `.with_for_update()`.
- [ ] Las cuentas se ordenan por `id` antes del lock.
- [ ] Se bloquean origen y destino en una sola consulta.
- [ ] Dos transferencias simultáneas no generan deadlock ni doble gasto.

**Evidencia en código:** `infrastructure/repositories.py` → `bloquear_cuentas`.

**Prueba sugerida (opcional):**

```bash
# Ejecutar dos transferencias en paralelo en PowerShell
1..2 | ForEach-Object -Parallel {
  Invoke-RestMethod -Method Post `
    -Uri "http://localhost:8000/api/v1/transferencias?tipo_transferencia=INTERNA" `
    -Headers @{ Authorization = "Bearer $using:TOKEN" } `
    -ContentType "application/json" `
    -Body '{"cuenta_destino":"ESPE-0002","monto":"10.00"}'
} -ThrottleLimit 2
```

### 5.4 Durabilidad

- [ ] PostgreSQL usa el volumen nombrado `novapay_postgres_data`.
- [ ] El volumen está declarado en `docker-compose.yml`.
- [ ] Tras `docker compose restart db`, los saldos e historial permanecen.

**Comando:**

```bash
docker compose exec db psql -U fintech -d fintech -c "SELECT numero_cuenta, saldo FROM cuentas;"
docker compose restart db
docker compose exec db psql -U fintech -d fintech -c "SELECT numero_cuenta, saldo FROM cuentas;"
```

---

## 6. Manejo de excepciones

| Requisito | Implementación | Código HTTP | Estado |
| --- | --- | --- | --- |
| Excepciones de dominio personalizadas | `domain/exceptions.py` | — | ✅ |
| `SaldoInsuficienteError` | Validador bajo lock | 400 | ✅ |
| `CuentaNoEncontradaError` | Repositorio / servicio | 404 | ✅ |
| `MismaCuentaError` | Validador | 422 | ✅ |
| `FalloTransaccionError` | Servicio (fallo simulado) | 500 | ✅ |
| `TokenInvalidoError` | Dependencia de auth | 401 | ✅ |
| Errores de validación Pydantic | Handler `RequestValidationError` | 422 | ✅ |
| Error no controlado | Handler global `Exception` | 500 | ✅ |
| Respuesta uniforme | `{error, mensaje, trace_id}` | — | ✅ |
| Registro del evento | Logger JSON + span con excepción | — | ✅ |

Checklist:

- [ ] Todos los handlers están registrados en `presentation/exception_handlers.py`.
- [ ] El frontend muestra `status + mensaje` en la consola.
- [ ] El `trace_id` aparece en la respuesta y en Loki/Tempo.
- [ ] No se exponen stack traces al cliente.

---

## 7. Observabilidad — 3 pilares

### 7.1 Logs (Loki)

- [ ] Logs en JSON (`JsonFormatter`).
- [ ] Niveles `INFO`, `WARNING`, `ERROR` utilizados correctamente.
- [ ] `trace_id` y `span_id` en cada línea.
- [ ] Envío asíncrono a Loki sin bloquear requests.
- [ ] Logs de request con método, ruta, status y duración.
- [ ] Sin contraseñas ni tokens en los logs.

**Evidencia:**

```bash
docker compose logs backend --tail=30
curl -s "http://localhost:3100/loki/api/v1/label/service/values"
```

### 7.2 Métricas (Prometheus)

- [ ] `/metrics` expuesto por `prometheus-fastapi-instrumentator`.
- [ ] Prometheus scrapea `backend:8000`.
- [ ] Dashboard muestra tráfico, errores y latencia.
- [ ] Target `fintech-backend` en estado `UP`.

**Evidencia:** http://localhost:9090/targets

### 7.3 Trazas (Tempo)

- [ ] SDK de OpenTelemetry configurado con resource `service.name=fintech-backend`.
- [ ] FastAPI y SQLAlchemy instrumentados.
- [ ] Span de negocio `transferencia.ejecutar`.
- [ ] Excepciones registradas en el span (`record_exception`).
- [ ] Collector recibe OTLP y exporta a Tempo.
- [ ] Traza visible en Grafana con jerarquía y spans SQL.

**Evidencia:** Grafana → Explore → Tempo → `{ resource.service.name = "fintech-backend" }`.

### 7.4 Correlación

- [ ] Loki tiene derived field `TraceID` → Tempo.
- [ ] Tempo tiene `tracesToLogsV2` → Loki.
- [ ] Los errores HTTP incluyen `trace_id` en el JSON.
- [ ] El header `X-Trace-Id` se devuelve al cliente.

---

## 8. Autenticación con Keycloak

- [ ] Realm `fintech` importado automáticamente.
- [ ] Cliente público `fintech-frontend` con Direct Access Grants.
- [ ] Usuarios `usuario1` y `usuario2` con contraseña `Password123!`.
- [ ] Cada usuario tiene su cuenta bancaria (`ESPE-0001`, `ESPE-0002`).
- [ ] Mapper de audiencia `fintech-api`.
- [ ] Login exitoso desde el frontend.
- [ ] Consulta autenticada (`/auth/me`, saldo, movimientos).
- [ ] Transferencia autenticada.
- [ ] Logout limpia tokens y revoca refresh token.
- [ ] Sin token → `401 Unauthorized`.
- [ ] Token inválido/expirado → `401`.
- [ ] Roles `user` presentes en el token.
- [ ] Validación local por JWKS (sin llamar a Keycloak por request).

**Evidencia:**

```bash
docker compose exec backend python -c "
import urllib.request, json
u='http://keycloak:8080/realms/fintech/.well-known/openid-configuration'
print(json.load(urllib.request.urlopen(u))['issuer'])
"
```

---

## 9. Docker y despliegue

| Servicio | Imagen / build | Puerto | Healthcheck | Volumen |
| --- | --- | --- | --- | --- |
| `db` | `postgres:16-alpine` | 5433 → 5432 | `pg_isready` | `novapay_postgres_data` |
| `backend` | `./backend` | 8000 | `/health` (curl) | — |
| `frontend` | `./frontend` | 3000 | `/healthz` (wget) | — |
| `keycloak` | `quay.io/keycloak/keycloak:26.0` | 8080 | — | import del realm |
| `otel-collector` | `otel/opentelemetry-collector-contrib:0.104.0` | 4317/4318 | — | — |
| `tempo` | `grafana/tempo:2.4.1` | 3200 | — | `novapay_tempo_data` |
| `loki` | `grafana/loki:3.0.0` | 3100 | — | `novapay_loki_data` |
| `prometheus` | `prom/prometheus:v2.53.0` | 9090 | — | `novapay_prometheus_data` |
| `grafana` | `grafana/grafana:11.1.0` | 3001 | — | `novapay_grafana_data` |

Checklist Docker:

- [ ] `docker compose config` válido.
- [ ] `docker compose up -d --build` levanta todo.
- [ ] Dependencias `depends_on` con healthchecks donde aplica.
- [ ] `restart: unless-stopped` en servicios.
- [ ] Imágenes con versión fija (no `latest`).
- [ ] Volúmenes nombrados para persistencia.
- [ ] Backend corre como usuario no root dentro del contenedor.
- [ ] Variables de entorno externalizadas (`.env.example`).
- [ ] Sin secretos reales en el repositorio.

---

## 10. Documentación obligatoria

- [ ] `README.md` con descripción, arquitectura, credenciales, arranque y capturas.
- [ ] `REQUISITOS_PROYECTO.md` (este documento).
- [ ] `GUIA_DEFENSA_15MIN.md` con guion cronometrado.
- [ ] Diagramas ASCII de arquitectura y estructura.
- [ ] Matriz SOLID con archivos.
- [ ] Matriz ACID con comandos de evidencia.
- [ ] Tabla de excepciones y códigos HTTP.
- [ ] Guía de troubleshooting.
- [ ] Espacios para capturas en `docs/capturas/`.

---

## 11. Reglas de la exposición de 15 minutos

- [ ] **0:00–2:00** Presentación del problema, alcance y arquitectura.
- [ ] **2:00–5:00** Levantamiento Docker y recorrido de contenedores.
- [ ] **5:00–6:30** Login Keycloak y consulta autenticada.
- [ ] **6:30–8:00** Transferencia exitosa y comisión.
- [ ] **8:00–9:00** Fallo simulado + ROLLBACK + persistencia.
- [ ] **9:00–9:45** Escenarios de error (401, saldo insuficiente, misma cuenta).
- [ ] **9:45–10:00** Grafana: métricas, logs y trazas.
- [ ] **10:00–13:30** Recorrido por el código y SOLID.
- [ ] **13:30–15:00** Conclusiones, decisiones y preguntas.

Reglas:

- [ ] No leer diapositivas: demostrar en el sistema.
- [ ] Tener el stack ya construido antes de iniciar (`--build` hecho).
- [ ] Tener una segunda pestaña con Swagger y Grafana listos.
- [ ] No reiniciar el stack completo durante la demo salvo necesidad.
- [ ] Si falla la red, usar `docker compose logs` y el dashboard local.
- [ ] Mostrar el reloj/tiempos y respetar el minuto asignado.
- [ ] Cerrar con una frase clara sobre valor arquitectónico.

---

## 12. Rúbrica de evaluación sugerida

| Criterio | Peso | Evidencia esperada | Autoevaluación |
| --- | --- | --- | --- |
| Arquitectura en capas | 20 % | Dependencias correctas, dominio aislado, composition root | ⬜ |
| SOLID | 20 % | Marcas `[SOLID - X]`, estrategias, comprobantes, interfaces | ⬜ |
| ACID | 20 % | ROLLBACK en vivo, CHECK, FOR UPDATE, volumen persistente | ⬜ |
| Autenticación | 10 % | Keycloak, JWT, 401, login/logout | ⬜ |
| Observabilidad | 15 % | Loki + Prometheus + Tempo + dashboard | ⬜ |
| Docker | 5 % | Compose reproducible, healthchecks, volúmenes | ⬜ |
| Exposición | 5 % | Claridad, tiempos, manejo de fallos | ⬜ |
| Documentación | 5 % | README + requisitos + guion | ⬜ |

---

## 13. Riesgos y mitigaciones

| Riesgo | Impacto | Mitigación |
| --- | --- | --- |
| Keycloak tarda en arrancar | Login falla al inicio | Esperar healthcheck / `docker compose logs keycloak`; demo inicia en 2:00 |
| Token expira durante la demo | 401 inesperado | El frontend refresca automáticamente; access token dura 30 min |
| Grafana sin datos | No se ven métricas | Generar tráfico antes de la demo; datasources ya aprovisionados |
| Puerto ocupado en la laptop | Stack no levanta | Verificar puertos y cambiar mapeos |
| Volumen con datos viejos | Saldos distintos a la demo | `docker compose down -v` antes de la exposición |
| Fallo de internet | No afecta | Todo es local; no hay CDN ni fuentes externas |

---

## 14. Firma de conformidad

| Rol | Nombre | Fecha | Firma |
| --- | --- | --- | --- |
| Estudiante | | | |
| Docente | | | |

> **Declaración:** el proyecto implementa y demuestra los requisitos anteriores en un entorno reproducible con Docker Compose.
