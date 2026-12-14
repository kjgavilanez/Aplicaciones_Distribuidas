# Autenticación con Keycloak, FastAPI y Cliente CLI

Proyecto de autenticación y autorización usando **Keycloak** como servidor de identidad
(OAuth 2.0 / OpenID Connect / JWT), una **API REST en FastAPI** que valida los tokens
con las claves públicas (JWKS) del realm, y un **cliente interactivo de consola** en
Python. Todo se ejecuta con **Docker** y **Docker Compose**, sin frontend web.

## Tecnologías utilizadas

| Tecnología | Uso en el proyecto |
|---|---|
| Keycloak 26.0.7 | Servidor de identidad, emisión de tokens y gestión de roles |
| Python 3.12 | Lenguaje de la API y del cliente CLI |
| FastAPI | Framework de la API REST |
| Uvicorn | Servidor de la API |
| PyJWT + JWKS | Validación de la firma y los claims del JWT |
| Requests | Cliente HTTP de la consola |
| Docker / Docker Compose | Contenerización y orquestación de los servicios |

## Estructura del proyecto

```
Autenticacion/
├── docker-compose.yml
├── keycloak/realm-export.json
├── api/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/{config,security,main}.py
└── cli/
    ├── Dockerfile
    ├── requirements.txt
    └── cli.py
```

## Credenciales de prueba

| Usuario | Contraseña | Roles |
|---|---|---|
| `user1` | `user1pass` | `usuario` |
| `admin1` | `admin1pass` | `usuario`, `admin` |

Consola de Keycloak: http://localhost:8080/admin — usuario `admin`, contraseña `admin`.

## Requisitos

- Docker Desktop o Docker Engine con Docker Compose v2.
- Puertos `8080` y `8000` disponibles.

## Configuración y levantamiento con Docker

1. Abrir una terminal en la carpeta del proyecto:

```bash
cd Autenticacion
```

2. Construir las imágenes y levantar Keycloak y la API:

```bash
docker compose up -d --build
```

3. Verificar que los servicios estén en ejecución:

```bash
docker compose ps
```

4. Comprobar la API en el navegador o con curl:

```bash
curl http://localhost:8000/publico
```

- API: http://localhost:8000
- Documentación Swagger: http://localhost:8000/docs
- Keycloak: http://localhost:8080

5. Ejecutar el cliente CLI de forma interactiva:

```bash
docker compose run --rm -it cli
```

6. Iniciar sesión en la CLI con `user1` / `user1pass` o `admin1` / `admin1pass`, probar
   las rutas `/publico`, `/perfil` y `/admin`, y finalmente cerrar sesión.

Para detener el proyecto:

```bash
docker compose down
```

Si los puertos están ocupados:

```bash
KEYCLOAK_PORT=8081 API_PORT=8001 docker compose up -d --build
```
