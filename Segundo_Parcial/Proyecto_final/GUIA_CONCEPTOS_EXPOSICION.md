# 🎤 Guion de exposición — NovaPay (10 minutos)

**Proyecto:** billetera digital con transferencias bancarias, autenticación con Keycloak y observabilidad completa.
> Regla: **primero se ve funcionar, después se explica el código**. No leas este documento en vivo: úsalo como guion.

---

## 0. Antes de empezar (T-10 minutos)

### Pestañas listas, en este orden

1. **Frontend:** http://localhost:3000
2. **Grafana:** http://localhost:3001/d/fintech-obs (`admin` / `admin`)
3. **Swagger:** http://localhost:8000/docs (opcional)
4. **VS Code abierto en** `backend/app`
5. **Terminal** en la carpeta del proyecto

### Verificación rápida

```powershell
docker compose ps
```

Deben estar **9 servicios**, con `db`, `backend` y `frontend` en `healthy`.

- [ ] Login `usuario1 / Password123!` funciona.
- [ ] Saldo inicial `$1,000.00` (si no: `docker compose down -v` y volver a levantar).
- [ ] El botón **“Probar sin token (401)”** responde 401.
- [ ] Grafana abre el dashboard **NovaPay | Observabilidad**.
- [ ] Haz **una transferencia y un login de prueba** antes de exponer para que Grafana tenga datos.
- [ ] Cronómetro visible.

---

## 2. Minuto a minuto

### 🕐 0:00 – 1:00 · Presentación

**Qué decir:**

> “Buenos días. Mi proyecto es **NovaPay**, una billetera digital con transferencias bancarias. Resuelve mover dinero entre cuentas de forma **segura, atómica y observable**.
>
> Está construido con frontend HTML/CSS/JS servido por Nginx, backend FastAPI en **cuatro capas** (dominio, aplicación, infraestructura y presentación), PostgreSQL como base transaccional, Keycloak como servidor de identidad y un stack de observabilidad con Loki, Prometheus, Tempo y Grafana.
>
> Todo se levanta con un solo `docker compose up`. En 10 minutos voy a mostrar el flujo real y luego el código donde se aplica SOLID, ACID, telemetría, observabilidad y autenticación.”

**Qué mostrar:** nada todavía, o el README con el diagrama de arquitectura.

---

### 🕑 1:00 – 2:00 · Qué hace el proyecto y su flujo

**Qué decir:**

> “El flujo es este: el usuario inicia sesión contra **Keycloak**, que devuelve un JWT. El frontend envía ese token al backend. FastAPI valida la firma y ejecuta la transferencia dentro de **una sola transacción** de PostgreSQL: bloquea las cuentas, debita el origen, acredita el destino y emite un comprobante.
>
> Si algo falla a mitad, PostgreSQL hace **ROLLBACK** y no queda dinero perdido ni movimientos incompletos.
>
> Cada paso genera **logs, métricas y trazas** correlacionadas por un `trace_id`. Eso permite investigar cualquier operación después.”

**Qué mostrar:** el diagrama del README o dibujarlo mentalmente:

```
Navegador :3000 → Keycloak :8080 → FastAPI :8000 → PostgreSQL
                                   ├→ Loki (logs)
                                   ├→ Prometheus (métricas)
                                   └→ Tempo (trazas)
```

---

### 🕒 2:00 – 2:45 · Requisitos y Docker

**Comando:**

```powershell
docker compose ps
```

**Qué decir:**

> “Son **nueve servicios**. El backend no arranca hasta que PostgreSQL está saludable y el frontend espera al backend. La comunicación interna usa nombres DNS de Docker: `db`, `keycloak`, `loki`, `tempo`.
>
> La base de datos **no hay que abrirla**: el backend crea las tablas y siembra las cuentas al arrancar. Los datos viven en el volumen `novapay_postgres_data`, por eso sobreviven a reinicios.
>
> Los requisitos principales están cumplidos: login, consulta, transferencia, comisión, comprobante, ROLLBACK, 401, errores de negocio, persistencia y observabilidad. La matriz completa está en `REQUISITOS_PROYECTO.md`.”

**Si preguntan “¿por qué parece que se levantó un solo servicio?”**

> “Docker Desktop agrupa los 9 contenedores bajo el proyecto `novapay`. `docker compose ps` los muestra todos; cada uno tiene una responsabilidad.”

**Evidencia opcional (5 s):**

```powershell
docker volume ls | findstr novapay
```

---

### 🕓 2:45 – 4:00 · Autenticación con Keycloak

**Acciones:**

1. Clic en la tarjeta **usuario1** → autocompleta credenciales.
2. **Entrar a mi cuenta**.
3. Mostrar saldo `$1,000.00`, cuenta `ESPE-0001` e historial.
4. Clic en **“Probar sin token (401)”**.
5. **Copiar el `trace_id`** del JSON de error (lo usarás en Grafana).

**Qué decir:**

> “El login no lo implementa mi backend: lo delega a **Keycloak**. El frontend pide un token al realm `fintech`; Keycloak verifica la contraseña contra un **hash con sal** y devuelve un JWT firmado con **RS256**.
>
> El backend valida **firma, emisor, audiencia y expiración** usando la clave pública del JWKS, sin llamar a Keycloak en cada petición. La contraseña nunca llega al backend ni se guarda en mi base.
>
> Sin token, la API responde **401** con un JSON uniforme que incluye el `trace_id`.”

**Frase clave:**
> “Keycloak responde **quién eres**; mi backend y PostgreSQL responden **qué puedes hacer y cuánto dinero tienes**.”

---

### 🕔 4:00 – 5:30 · Transferencia, comisión y comprobante

**Acciones:**

1. Tipo **Interna**, destino `ESPE-0002`, monto `100.00`, descripción `Demo interna`.
2. Mostrar que la comisión es `$0.00` y transferir.
3. Mostrar el **folio** del comprobante y el saldo actualizado.
4. Cambiar a **Interbancaria**, monto `100.00`.
5. Mostrar comisión `$2.00` (1.5 % + $0.50) y total `$102.00`.
6. Transferir y mostrar el nuevo saldo.

**Qué decir:**

> “La comisión no está en un `if` dentro del servicio. Hay una clase abstracta **EstrategiaTransferencia** con dos implementaciones: interna sin costo e interbancaria con 1.5 % + 50 centavos. El servicio solo llama `calcular_comision`. Si mañana agrego una transferencia internacional, creo otra estrategia y no toco el servicio: eso es **Open/Closed**.
>
> El comprobante también es intercambiable: digital o contable. Ambos respetan el mismo contrato, así que el flujo no cambia: eso es **Liskov**.”

**Opcional (10 s):** en Swagger, `POST /api/v1/transferencias?formato_comprobante=contable` para mostrar los asientos de partida doble.

---

### 🕕 5:30 – 7:00 · ACID: ROLLBACK y durabilidad

**Acciones:**

1. Activar **“Simular fallo en cuenta destino”**.
2. Destino `ESPE-0002`, monto `50.00`.
3. Transferir → mostrar **HTTP 500** `FALLO_TRANSACCION_SIMULADO`.
4. Mostrar el saldo: **no cambió**.
5. Mostrar el historial: **no hay movimiento nuevo**.

**Qué decir:**

> “Para demostrar atomicidad, el backend debita el origen e inserta el movimiento, y **después** lanza una excepción antes de acreditar el destino. Todo está dentro de `with db.begin()`.
>
> Al fallar, PostgreSQL ejecuta **ROLLBACK** y revierte el débito y los movimientos ya escritos. El saldo que ven es exactamente el mismo: no hay estados intermedios.
>
> La **consistencia** está reforzada con `CHECK (saldo >= 0)` en PostgreSQL y validación `gt=0` en Pydantic. El **aislamiento** usa `SELECT ... FOR UPDATE` ordenado por `id` para evitar dobles gastos y deadlocks.
>
> La **durabilidad** la da el volumen nombrado `novapay_postgres_data`.”

**Evidencia rápida (5 s):**

```powershell
docker compose exec db psql -U fintech -d fintech -c "SELECT numero_cuenta, saldo FROM cuentas ORDER BY id;"
```

> Si sobra tiempo: `docker compose restart db`, esperar ~8 s y consultar de nuevo. Los saldos siguen ahí.

---

### 🕖 7:00 – 7:40 · Escenarios de error

**Acciones rápidas:**

1. Transferir `99999.00` → **400 SALDO_INSUFICIENTE**.
2. Destino `ESPE-0001` con usuario1 → **422 MISMA_CUENTA**.
3. (Opcional) Monto `0` → **422 VALIDACION**.

**Qué decir:**

> “Los errores de negocio son excepciones de dominio: `SaldoInsuficienteError`, `MismaCuentaError`, `CuentaNoEncontradaError`, `FalloTransaccionError`. Un manejador global las traduce a 400, 404, 422 o 500 con el mismo JSON `{error, mensaje, trace_id}`.
>
> No se exponen trazas internas al cliente; el detalle queda en los logs y en la traza.”

---

### 🕗 7:40 – 8:30 · Observabilidad: los 3 pilares

**Acción:** cambiar a Grafana (`/d/fintech-obs`).

**Qué decir, señalando los paneles:**

> “Un solo dashboard concentra los tres pilares:
>
> **Métricas** desde Prometheus: tráfico, errores 4xx/5xx y latencia.
>
> **Logs** desde Loki: cada línea es JSON con método, ruta, status, duración y `trace_id`. El envío es asíncrono, así que si Loki falla la API sigue funcionando.
>
> **Trazas** desde Tempo: la jerarquía `POST /transferencias → transferencia.ejecutar → SELECT/UPDATE` con los spans de SQLAlchemy.”

**Correlación (lo más importante, 15 s):**

> “Este es el `trace_id` que copié del error 401. Lo busco en Loki y me lleva a la misma traza en Tempo. Ese es el valor real: un solo identificador conecta error, log y traza.”

**Frase:**
> “La telemetría es OpenTelemetry, el estándar abierto. No usamos Logfire; si quisiéramos, solo cambiaría el exportador, no el código.”

**Si Grafana no carga:** abrir http://localhost:9090/targets y mostrar `fintech-backend: up`; los logs están en `docker compose logs backend`.

---

### 🕘 8:30 – 9:40 · SOLID en el código (70 segundos)

Abrir los archivos en este orden y decir **una frase por cada uno**:

| Tiempo | Archivo | Frase |
|---|---|---|
| 8:30 | `backend/app/domain/strategies.py` | **O:** “El servicio no sabe qué estrategia usa; agregar una nueva no lo modifica.” |
| 8:45 | `backend/app/domain/comprobantes.py` | **L:** “Digital y contable son sustituibles: mismo contrato, mismo flujo.” |
| 9:00 | `backend/app/domain/interfaces.py` | **I:** “Consulta solo ve interfaces de lectura; no puede escribir saldos.” |
| 9:15 | `backend/app/presentation/dependencies.py` | **D:** “El composition root inyecta abstracciones con `Depends()`; PostgreSQL y Keycloak son detalles.” |
| 9:30 | `backend/app/application/transferencia_service.py` | **S + ACID:** “Orquesta el caso de uso y abre `with transaccion()`; si falla, ROLLBACK.” |

**Cómo encontrarlos rápido en VS Code:** `Ctrl+Shift+F` y buscar `[SOLID - O]`, `[SOLID - L]`, etc.

**Frase de cierre del bloque:**
> “Cada archivo tiene el marcador justo en la línea donde aplica el principio, no solo al inicio.”

---

### 🕙 9:40 – 10:00 · Cierre

**Qué decir:**

> “En resumen: NovaPay demuestra una arquitectura en capas real, reglas de negocio desacopladas con estrategias y comprobantes, transacciones ACID verificadas con un ROLLBACK en vivo, identidad delegada a Keycloak y observabilidad completa con los tres pilares correlacionados.
>
> Todo se levanta con un comando y es reproducible. La decisión clave fue **depender de abstracciones** y **no mezclar formato, negocio e integridad**.
>
> ¿Preguntas?”

---

## 3. Qué es cada concepto (chuleta de una línea)

| Concepto | Definición para decir | Herramienta | Dónde se ve |
|---|---|---|---|
| **SOLID** | Cinco principios para que el código sea mantenible y extensible. | Python, ABC/Protocols, `Depends()` | Backend |
| **S** | Una clase, una responsabilidad. | — | Routers, servicios, repos |
| **O** | Extender sin modificar. | Strategy | `strategies.py` |
| **L** | Las subclases sustituyen a la base sin romper. | Herencia | `comprobantes.py` |
| **I** | Interfaces pequeñas y específicas. | Protocols | `interfaces.py` |
| **D** | Depender de abstracciones, no de implementaciones. | `Depends()` | `dependencies.py` |
| **ACID** | Garantías de una transacción: atómica, consistente, aislada, duradera. | PostgreSQL | `repositories.py`, `models.py` |
| **Telemetría** | Instrumentar el software para emitir trazas y métricas. | OpenTelemetry | `telemetry.py` |
| **Observabilidad** | Entender el estado interno a partir de logs, métricas y trazas. | Loki, Prometheus, Tempo, Grafana | Dashboard |
| **Autenticación** | Verificar la identidad del usuario. | Keycloak (OIDC/JWT) | `keycloak_client.py` |

---

## 3.1 ¿Esto es microservicios? (pregunta típica)

**Microservicio** = capacidad de negocio desplegable de forma independiente, con su propia base de datos y comunicación por red/eventos. Aquí **toda la lógica financiera vive en un solo backend** y hay **una sola base de negocio**.

**Por qué no microservicios:**
- La transferencia necesita ACID local entre dos cuentas; partirla obligaría a sagas/eventos y consistencia eventual.
- La demo dura 10 minutos: un solo backend es más simple de desplegar, explicar y depurar.
- El dominio es pequeño; dividirlo agregaría latencia y complejidad operativa sin beneficio.

**Pero está preparado para evolucionar:** identidad y observabilidad ya están externalizadas, y el backend está separado por módulos e interfaces. Se podría extraer un servicio de transferencias sin reescribir el dominio.

**Frase para el docente:**
> “Tener nueve contenedores no me convierte en microservicios. Es un monolito modular: un solo backend con la lógica de negocio, y los demás contenedores son infraestructura (datos, identidad y observabilidad). Docker es el empaquetado, no la arquitectura. SOLID se aplica dentro del código; la separación de contenedores es responsabilidad única a nivel de infraestructura.”

---


## 4. Lista de archivos comentados (solo referencia)

> Todos tienen el marcador `# [CONCEPTO]` **en la línea donde se aplica**.

**SOLID — S**
```
backend/app/domain/entities.py
backend/app/domain/exceptions.py
backend/app/application/transferencia_service.py
backend/app/application/consulta_service.py
backend/app/application/validators.py
backend/app/infrastructure/repositories.py
backend/app/presentation/exception_handlers.py
backend/app/presentation/schemas.py
```

**SOLID — O**
```
backend/app/domain/strategies.py
backend/app/application/transferencia_service.py
backend/app/presentation/dependencies.py
```

**SOLID — L**
```
backend/app/domain/comprobantes.py
backend/app/application/transferencia_service.py
backend/app/presentation/dependencies.py
backend/app/infrastructure/repositories.py
```

**SOLID — I**
```
backend/app/domain/interfaces.py
backend/app/application/consulta_service.py
backend/app/infrastructure/repositories.py
backend/app/presentation/routers/cuentas.py
```

**SOLID — D**
```
backend/app/domain/strategies.py
backend/app/domain/interfaces.py
backend/app/application/transferencia_service.py
backend/app/application/consulta_service.py
backend/app/infrastructure/database.py
backend/app/infrastructure/keycloak_client.py
backend/app/infrastructure/repositories.py
backend/app/presentation/dependencies.py
backend/app/presentation/routers/transferencias.py
```

**ACID — Atomicidad (A)**
```
backend/app/domain/exceptions.py
backend/app/application/transferencia_service.py
backend/app/infrastructure/repositories.py
backend/app/infrastructure/database.py
```

**ACID — Consistencia (C)**
```
backend/app/infrastructure/models.py
backend/app/infrastructure/repositories.py
backend/app/application/validators.py
backend/app/presentation/schemas.py
```

**ACID — Aislamiento (I)**
```
backend/app/domain/interfaces.py
backend/app/application/transferencia_service.py
backend/app/infrastructure/repositories.py
```

**ACID — Durabilidad (D)**
```
backend/app/infrastructure/database.py
docker-compose.yml
```

**Telemetría**
```
backend/app/infrastructure/telemetry.py
backend/app/presentation/routers/transferencias.py
backend/app/main.py
docker-compose.yml
```

**Observabilidad**
```
backend/app/infrastructure/logging_config.py
backend/app/presentation/middleware.py
backend/app/presentation/exception_handlers.py
backend/app/presentation/schemas.py
backend/app/main.py
docker-compose.yml
```

**Autenticación**
```
backend/app/domain/entities.py
backend/app/domain/exceptions.py
backend/app/domain/interfaces.py
backend/app/infrastructure/keycloak_client.py
backend/app/presentation/dependencies.py
backend/app/presentation/exception_handlers.py
backend/app/presentation/routers/auth.py
backend/app/presentation/routers/cuentas.py
backend/app/presentation/routers/transferencias.py
frontend/public/js/app.js
docker-compose.yml
```

---

## 7. Frase final

> “NovaPay no es un CRUD: es una operación financiera con transacciones ACID reales, identidad delegada y observabilidad correlacionada. La arquitectura permite cambiar PostgreSQL, Keycloak o el destino de la telemetría sin reescribir las reglas de negocio.”
