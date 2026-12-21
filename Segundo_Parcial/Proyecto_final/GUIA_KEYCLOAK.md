# 🔐 Guía completa de Keycloak para la defensa — NovaPay

**Objetivo:** entender qué es Keycloak, por qué está en el proyecto, cómo fluye la autenticación, dónde se guardan las contraseñas y qué tan segura es la configuración actual.

---

## 1. ¿Qué es Keycloak?

Keycloak es un **servidor de identidad** (Identity and Access Management, IAM) de código abierto, mantenido por Red Hat. No es una librería que se instala dentro del backend: es un **servicio independiente** que:

- Guarda usuarios y credenciales.
- Verifica contraseñas.
- Emite **tokens JWT** firmados.
- Gestiona sesiones, roles, permisos, expiración y refresh.
- Ofrece login web, recuperación de contraseña, MFA, bloqueo por intentos fallidos, federación con LDAP/AD, SSO, etc.

En NovaPay se ejecuta como el contenedor `novapay-keycloak-1` en el puerto **8080**.

**Frase para la exposición:**
> "Keycloak es el guardián de la identidad. Mi backend no sabe verificar contraseñas: recibe un token firmado por Keycloak y comprueba la firma. Así delego una responsabilidad crítica a una herramienta especializada en lugar de reinventarla."

---

## 2. ¿Por qué se usa en este proyecto?

Sin Keycloak, el backend tendría que:

- Guardar contraseñas (riesgo alto).
- Hashear y comparar credenciales.
- Emitir y firmar tokens.
- Gestionar expiración, refresh, logout, bloqueos.
- Implementar recuperación de contraseña y roles.

Con Keycloak, el backend solo hace dos cosas:

1. **Exigir** el header `Authorization: Bearer <token>`.
2. **Validar** la firma y los claims del token con la clave pública de Keycloak.

**Qué NO hace Keycloak en este proyecto:**

- No guarda cuentas bancarias ni saldos (eso vive en PostgreSQL).
- No decide si hay saldo suficiente (eso es regla de negocio).
- No autoriza transferencias por monto (solo identifica al usuario).
- No conoce el número de cuenta: el backend relaciona `preferred_username` con `cuentas.propietario_username`.

**Separación de responsabilidades:**
> Keycloak responde **"¿quién eres?"**. El backend y PostgreSQL responden **"¿qué puedes hacer y cuánto dinero tienes?"**.

---

## 3. Conceptos clave (glosario)

| Concepto | Qué es en NovaPay |
|---|---|
| **Realm** | Espacio aislado llamado `fintech`. Contiene usuarios, roles y clientes. Otro realm no ve estos datos. |
| **Client** | Aplicación que usa Keycloak. Aquí: `fintech-frontend` (la SPA de Nginx). |
| **User** | `usuario1` (Ana Torres) y `usuario2` (Luis Vega). |
| **Role** | `user` y `admin` (realm roles). Los usuarios demo tienen `user`. |
| **Protocol Mapper** | Regla que agrega claims al token. Aquí: `audiencia-fintech-api` agrega `aud = fintech-api`. |
| **Access token** | JWT de corta duración (30 min) que el frontend envía al backend. |
| **Refresh token** | Token para obtener un nuevo access token sin volver a pedir contraseña. |
| **ID token** | JWT con datos del usuario (nombre, email). No se usa para autorizar la API. |
| **JWKS** | URL con las claves públicas de Keycloak para verificar firmas. |
| **Issuer (`iss`)** | `http://localhost:8080/realms/fintech`. Identifica quién emitió el token. |
| **Audience (`aud`)** | `fintech-api`. Identifica para qué API es válido el token. |
| **Direct Access Grants** | Flujo que permite enviar usuario/contraseña directo al endpoint de token (usado en la demo). |
| **Authorization Code + PKCE** | Flujo recomendado para SPAs en producción (redirige al login de Keycloak). |

---

## 4. Cómo funciona en NovaPay (flujo real)

```
┌──────────────┐        1. POST /token (usuario + contraseña)        ┌────────────┐
│  Navegador   │ ────────────────────────────────────────────────► │  Keycloak  │
│  (Nginx)     │                                                   │   :8080    │
│              │ ◄──────── 2. access_token + refresh_token ─────── │            │
└──────┬───────┘                                                   └─────┬──────┘
       │                                                                 │
       │ 3. GET /api/...  Authorization: Bearer <access_token>           │
       ▼                                                                 │
┌──────────────┐   4. GET /certs (JWKS, se cachea)                      │
│   FastAPI    │ ──────────────────────────────────────────────────────┘
│    :8000     │   5. valida firma RS256, iss, aud, exp localmente
└──────┬───────┘
       │ 6. username = preferred_username
       ▼
┌──────────────┐
│ PostgreSQL   │  busca la cuenta por propietario_username
└──────────────┘
```

### Paso 1 — Login (frontend → Keycloak)

`frontend/public/js/app.js` llama a:

```
POST http://localhost:8080/realms/fintech/protocol/openid-connect/token
Content-Type: application/x-www-form-urlencoded

grant_type=password
client_id=fintech-frontend
username=usuario1
password=Password123!
```

Keycloak busca al usuario, verifica la contraseña contra su **hash guardado**, revisa que la cuenta esté habilitada y emite los tokens.

### Paso 2 — Tokens

Respuesta (resumida):

```json
{
  "access_token": "eyJhbGciOiJSUzI1NiIs...",
  "expires_in": 1800,
  "refresh_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "Bearer"
}
```

El **access token** es un JWT con tres partes: `header.payload.signature`.

Payload típico:

```json
{
  "iss": "http://localhost:8080/realms/fintech",
  "aud": "fintech-api",
  "sub": "8f14e45f-...",
  "preferred_username": "usuario1",
  "realm_access": { "roles": ["user"] },
  "exp": 1799999999,
  "iat": 1799998199
}
```

> **Importante:** el JWT está **firmado, no cifrado**. Cualquiera puede leer el payload (por eso no se pone información secreta), pero **no puede modificarlo** sin invalidar la firma.

### Paso 3 — Frontend guarda y usa el token

- Se guarda en **`sessionStorage`** (`novapay.tokens`), no en `localStorage`.
- Se adjunta en cada request: `Authorization: Bearer <access_token>`.
- Si el access token expira, se usa el **refresh token** para renovarlo sin pedir contraseña.
- Al cerrar sesión, se llama al endpoint de logout y se limpia `sessionStorage`.

### Paso 4 — Backend valida (sin llamar a Keycloak por request)

Archivo: `backend/app/infrastructure/keycloak_client.py`

1. Descarga las claves públicas desde:
   `http://keycloak:8080/realms/fintech/protocol/openid-connect/certs` (JWKS).
2. Las cachea 5 minutos.
3. Verifica:
   - **Firma RS256** con la clave pública.
   - **`iss`** = `http://localhost:8080/realms/fintech`.
   - **`aud`** = `fintech-api` (agregado por el mapper).
   - **`exp`** (no expirado) e **`iat`**.
4. Extrae `preferred_username` y roles.

Si algo falla → `TokenInvalidoError` → HTTP **401** con `trace_id`.

**Frase:**
> "El backend no consulta a Keycloak en cada petición: valida la firma localmente con la clave pública. Eso es rápido y soporta caídas temporales de Keycloak para tokens ya emitidos."

---

## 5. ¿Dónde guarda Keycloak las contraseñas?

### 5.1 Nunca en texto claro (dentro de su base)

Cuando Keycloak importa o recibe una contraseña:

1. Genera un **hash con sal** (por defecto PBKDF2-SHA256; también soporta Argon2).
2. Guarda **solo** el hash, la sal y los parámetros en su base de datos.
3. Al hacer login, hashea la contraseña recibida y compara.
4. La contraseña original **no se puede recuperar**, solo restablecer.

Por eso, en la consola de administración, la contraseña de un usuario **no se puede ver**: solo se puede **resetear**.

### 5.2 ¿Dónde está esa base?

En NovaPay, Keycloak corre con `start-dev`, que usa **H2 embebida** dentro del contenedor (`/opt/keycloak/data`). El contenedor **no tiene volumen**, por eso:

- Al hacer `docker compose down`, se pierden usuarios/sesiones.
- Al volver a levantar, `--import-realm` reimporta `realm-export.json`.

En producción se usa **PostgreSQL dedicado** y el modo `start` (no `start-dev`):

```bash
# Ejemplo conceptual de producción
KC_DB=postgres
KC_DB_URL=jdbc:postgresql://keycloak-db:5432/keycloak
KC_HOSTNAME=auth.midominio.com
KC_HTTPS_CERTIFICATE_FILE=...
```

> La base de datos de Keycloak (identidades) es **independiente** de la base de datos del negocio (cuentas y movimientos). Son dos mundos distintos.

### 5.3 El archivo `realm-export.json` sí contiene contraseñas en claro

En `keycloak/realm-export.json` los usuarios tienen:

```json
"credentials": [{ "type": "password", "value": "Password123!", "temporary": false }]
```

Esto es **necesario para la importación inicial**: Keycloak lee ese valor y lo hashea al crear el usuario. **No queda en texto claro dentro de Keycloak.**

Pero es un **riesgo de repositorio**: cualquiera con acceso al código conoce las credenciales demo. Es aceptable solo porque:

- Son cuentas de demostración sin datos reales.
- La demo es local.
- La contraseña es pública a propósito para el evaluador.

**En producción se debe:**

- No versionar contraseñas.
- Crear usuarios con contraseña **temporal** (`temporary: true`) y forzar cambio.
- Inyectar secretos por variables de entorno o un gestor de secretos.
- O crear usuarios vía Admin API fuera del repositorio.

### 5.4 ¿Y el administrador de Keycloak?

Se crea con:

```yaml
KC_BOOTSTRAP_ADMIN_USERNAME: admin
KC_BOOTSTRAP_ADMIN_PASSWORD: admin
```

Es una credencial **solo para la demo**. En producción: contraseña fuerte, en secreto, y consola restringida por red.

---

## 6. ¿Es segura la configuración actual?

### 6.1 Lo que ya es seguro (bien hecho)

| Práctica | Dónde |
|---|---|
| Contraseñas hasheadas con sal, nunca en claro en la BD | Keycloak |
| JWT firmado **RS256** (clave privada solo en Keycloak) | `defaultSignatureAlgorithm: RS256` |
| Validación de **firma, issuer, audience y expiración** | `keycloak_client.py` |
| Claves públicas vía **JWKS** con caché y rotación | `PyJWKClient` |
| Access token de vida corta (**30 min**) | `accessTokenLifespan: 1800` |
| Registro de usuarios deshabilitado | `registrationAllowed: false` |
| Cliente **público** sin secreto (correcto para SPA) | `publicClient: true` |
| Roles en el token (`realm_access.roles`) | mapper por defecto |
| Sin contraseñas en la base del negocio ni en logs | Backend no las toca |
| Token guardado en **sessionStorage**, no en cookie persistente | `app.js` |

### 6.2 Decisiones aceptables solo para la demo

| Configuración | Riesgo | Producción |
|---|---|---|
| HTTP sin TLS (`start-dev`) | Tokens y contraseñas viajan sin cifrar | HTTPS obligatorio |
| **Password grant** (Direct Access Grants) | El frontend maneja la contraseña; OAuth 2.1 lo deprecia | Authorization Code + PKCE |
| `admin/admin` | Credencial trivial | Secreto fuerte + restricción de red |
| `bruteForceProtected: false` | Sin bloqueo por intentos fallidos | Activar brute force detection |
| `revokeRefreshToken: false` | Refresh reutilizable | Rotación + revocación |
| `webOrigins: ["*"]` | CORS amplio | Orígenes exactos |
| Contraseñas en `realm-export.json` | Cualquiera con el repo las ve | Secretos fuera del repo / temporales |
| Keycloak sin volumen | Datos efímeros | PostgreSQL + backups |
| Sin MFA | Solo contraseña | TOTP/WebAuthn para admin |

**Respuesta honesta para el docente:**
> "La herramienta es segura y estándar. Mi configuración es deliberadamente de demo: HTTP local, password grant y credenciales conocidas para que el evaluador pueda entrar. En producción cambiaría a HTTPS, Authorization Code + PKCE, secretos gestionados, brute-force protection y PostgreSQL persistente. La arquitectura ya está preparada: el backend solo valida JWT, así que cambiar el flujo de login no afecta la API."

---

## 7. Cómo explorar Keycloak en la demo

1. Abrir http://localhost:8080
2. Consola de administración → `admin` / `admin`
3. Seleccionar el realm **fintech** (arriba a la izquierda).
4. **Users** → `usuario1`:
   - Ver nombre, email, estado, roles.
   - Pestaña **Credentials** → no muestra la contraseña; permite **resetearla**.
   - Pestaña **Sessions** → sesiones activas.
5. **Clients** → `fintech-frontend`:
   - `Public client: ON`
   - `Direct access grants: ON`
   - `Standard flow: ON`
   - **Client scopes / Mappers** → `audiencia-fintech-api`.
6. **Realm settings** → Tokens: vida del access token (30 min).
7. **Realm settings** → Keys: clave RS256 activa (la privada nunca sale de Keycloak).

**Demo de seguridad sugerida:**
- Mostrar que la contraseña no se puede ver, solo cambiar.
- Abrir https://jwt.io y pegar un access token: se ve el payload, pero si cambias un carácter la firma se invalida.
- Botón **"Probar sin token"** → 401.

---

## 8. Archivos del proyecto relacionados

| Archivo | Responsabilidad |
|---|---|
| `keycloak/realm-export.json` | Define realm, usuarios, roles, cliente y mapper de audiencia. |
| `docker-compose.yml` (servicio `keycloak`) | Imagen 26.0, `start-dev`, `--import-realm`, puerto 8080, montaje del JSON. |
| `frontend/public/js/app.js` | Login, refresh, logout, guarda tokens en `sessionStorage`, adjunta Bearer. |
| `backend/app/config.py` | `keycloak_issuer`, `keycloak_jwks_url`, `keycloak_audience`. |
| `backend/app/infrastructure/keycloak_client.py` | Validación local del JWT (firma, iss, aud, exp) y extracción del usuario/roles. |
| `backend/app/presentation/dependencies.py` | `get_current_user()` exige Bearer y llama al validador. |
| `backend/app/domain/interfaces.py` | `IValidadorToken` (abstracción que permite cambiar de IdP). |
| `backend/app/presentation/exception_handlers.py` | Convierte `TokenInvalidoError` en 401 uniforme. |

---

## 9. Configuración actual explicada

### Realm

| Campo | Valor | Significado |
|---|---|---|
| `realm` | `fintech` | Nombre del espacio de identidad. |
| `sslRequired` | `external` | Exige HTTPS para clientes externos (en local se permite HTTP). |
| `registrationAllowed` | `false` | Nadie se registra solo; los usuarios los crea el administrador. |
| `bruteForceProtected` | `false` | Sin bloqueo por intentos fallidos (demo). |
| `accessTokenLifespan` | `1800` | Access token válido 30 minutos. |
| `revokeRefreshToken` | `false` | El refresh no se revoca al usarse (demo). |

### Cliente `fintech-frontend`

| Campo | Valor | Significado |
|---|---|---|
| `publicClient` | `true` | SPA sin secreto: no se puede guardar un secreto en el navegador. |
| `standardFlowEnabled` | `true` | Permite Authorization Code (listo para producción). |
| `directAccessGrantsEnabled` | `true` | Permite password grant (usado por la demo). |
| `redirectUris` | `http://localhost:3000/*` | A dónde puede volver tras login. |
| `webOrigins` | `*` | CORS amplio (demo). |
| Mapper `audiencia-fintech-api` | `fintech-api` | Agrega la audiencia que el backend exige. |

### Usuarios

| Usuario | Contraseña | Rol | Cuenta asociada |
|---|---|---|---|
| `usuario1` | `Password123!` | `user` | `ESPE-0001` (Ana Torres) |
| `usuario2` | `Password123!` | `user` | `ESPE-0002` (Luis Vega) |

---

## 10. Preguntas frecuentes de defensa

**¿Por qué Keycloak y no autenticación propia?**
Porque implementar login seguro (hash, tokens, refresh, bloqueo, recuperación, MFA) es costoso y propenso a errores. Keycloak ya lo resuelve y es estándar OIDC.

**¿Keycloak guarda las contraseñas?**
Sí, pero **hasheadas con sal**; nunca en texto claro y nunca las devuelve. Solo permite restablecerlas.

**¿El backend ve la contraseña?**
No. El frontend la envía directo a Keycloak; el backend solo recibe el token.

**¿El token contiene la contraseña?**
No. Contiene identidad, roles, emisor, audiencia y expiración. Está firmado, no cifrado: se puede leer, no modificar.

**¿Qué pasa si Keycloak se cae?**
Los tokens ya emitidos siguen validándose localmente hasta expirar (JWKS cacheado). Los logins nuevos fallan hasta que vuelva.

**¿Por qué validan el token localmente y no con introspección?**
Rendimiento y disponibilidad: evita una llamada a Keycloak por request. La firma RS256 garantiza autenticidad.

**¿Por qué el cliente es público?**
Porque es una SPA: cualquier secreto en el navegador es visible. Lo correcto es cliente público + PKCE en producción.

**¿Cómo se cierra sesión?**
El frontend llama a `/protocol/openid-connect/logout` con el refresh token, Keycloak invalida la sesión y se limpia `sessionStorage`.

**¿Se pueden agregar más usuarios?**
Sí: consola de Keycloak, Admin REST API o un nuevo `realm-export.json`. El backend no cambia.

**¿Se puede integrar con Google/LDAP?**
Sí, Keycloak federa identidades (LDAP/AD, OIDC, SAML, redes sociales) sin tocar el backend.

**¿Dónde veo los intentos fallidos?**
En la consola (Events → Login events) o en los logs del contenedor. En la demo el brute force está desactivado, pero se puede activar en Realm settings → Security defenses.

---

## 11. Comandos útiles

```powershell
# Ver el contenedor
docker compose ps keycloak

# Logs
docker compose logs keycloak --tail=50

# Comprobar que el realm responde
curl.exe -s http://localhost:8080/realms/fintech

# Ver el documento OIDC (endpoints, issuer)
curl.exe -s http://localhost:8080/realms/fintech/.well-known/openid-configuration

# Obtener un token manualmente (PowerShell)
$body = @{ grant_type="password"; client_id="fintech-frontend"; username="usuario1"; password="Password123!" }
$tok = (Invoke-RestMethod -Method Post `
  -Uri "http://localhost:8080/realms/fintech/protocol/openid-connect/token" `
  -Body $body).access_token

# Ver el payload del JWT (sin validar)
$p = $tok.Split('.')[1].Replace('-','+').Replace('_','/')
$p = $p.PadRight($p.Length + ((4 - ($p.Length % 4)) % 4), '=')
[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($p))

# Ver las claves públicas (JWKS)
curl.exe -s http://localhost:8080/realms/fintech/protocol/openid-connect/certs

# Usar el token contra la API
curl.exe -s http://localhost:8000/api/v1/auth/me -H "Authorization: Bearer $tok"
```

---

## 12. Resumen de una frase

> **Keycloak es el servidor de identidad del proyecto: guarda usuarios con contraseñas hasheadas, emite JWT firmados y permite que el backend solo valide la firma. La configuración actual es de demo; la arquitectura ya está lista para endurecerla en producción.**
