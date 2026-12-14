#!/usr/bin/env python3
"""Cliente interactivo de consola para la API protegida con Keycloak.

"""

import base64
import getpass
import json
import os
import sys
import time
from datetime import datetime, timezone
from typing import Any

import requests

# Configuracion se puede sobrescribir con variables de entorno

KEYCLOAK_URL = os.getenv("KEYCLOAK_URL", "http://localhost:8080").rstrip("/")
KEYCLOAK_REALM = os.getenv("KEYCLOAK_REALM", "demo-realm")
KEYCLOAK_CLIENT_ID = os.getenv("KEYCLOAK_CLIENT_ID", "api-cli")
API_URL = os.getenv("API_URL", "http://localhost:8000").rstrip("/")

TOKEN_ENDPOINT = (
    f"{KEYCLOAK_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/token"
)
LOGOUT_ENDPOINT = (
    f"{KEYCLOAK_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/logout"
)

TIEMPO_ESPERA = 15  # segundos para cada peticion HTTP

SEPARADOR = "=" * 66
SUBRAYADO = "-" * 66

# Utilidades

def limpiar_pantalla() -> None:
    """Limpia la terminal (funciona en Linux, macOS y Windows)."""
    os.system("cls" if os.name == "nt" else "clear")


def pausar() -> None:
    input("\nPresiona Enter para volver al menu...")


def decodificar_jwt(token: str) -> dict[str, Any]:
    """Decodifica el payload de un JWT sin verificar la firma.

    Se usa unicamente para mostrar informacion al usuario. La validacion real
    de la firma la realiza la API con las claves publicas (JWKS) de Keycloak.
    """
    try:
        segmento = token.split(".")[1]
        segmento += "=" * (-len(segmento) % 4)
        contenido = base64.urlsafe_b64decode(segmento.encode("utf-8"))
        return json.loads(contenido.decode("utf-8"))
    except (IndexError, ValueError, json.JSONDecodeError):
        return {}


def formatear_fecha(timestamp: int | float | None) -> str:
    """Convierte un timestamp UNIX a una fecha legible en hora local."""
    if not timestamp:
        return "No disponible"
    try:
        return datetime.fromtimestamp(timestamp, tz=timezone.utc).astimezone().strftime(
            "%Y-%m-%d %H:%M:%S"
        )
    except (OverflowError, OSError, ValueError):
        return "No disponible"


def imprimir_json(datos: Any) -> None:
    """Imprime un objeto Python como JSON legible."""
    if isinstance(datos, (dict, list)):
        print(json.dumps(datos, indent=2, ensure_ascii=False))
    else:
        print(datos)


# Cliente CLI
class ClienteCLI:
    """Encapsula el estado de la sesion y las llamadas a Keycloak y la API."""

    def __init__(self) -> None:
        self.sesion = requests.Session()
        self.access_token: str | None = None
        self.refresh_token: str | None = None
        self.id_token: str | None = None
        self.expira_en: float = 0.0
        self.usuario: str | None = None

    # --------------------------- Estado de sesion ---------------------------
    @property
    def autenticado(self) -> bool:
        return self.access_token is not None

    def cerrar_sesion_local(self) -> None:
        """Elimina los tokens de la memoria del cliente."""
        self.access_token = None
        self.refresh_token = None
        self.id_token = None
        self.expira_en = 0.0
        self.usuario = None

    def segundos_restantes(self) -> int:
        return max(0, int(self.expira_en - time.time()))

    # ------------------------------ Keycloak -------------------------------
    def iniciar_sesion(self) -> None:
        """Solicita usuario y contrasena y obtiene los tokens desde Keycloak."""
        print(SUBRAYADO)
        print("INICIO DE SESION (Direct Access Grants)")
        print(SUBRAYADO)
        usuario = input("Usuario: ").strip()
        if not usuario:
            print("\n[ERROR] Debes ingresar un usuario.")
            pausar()
            return

        try:
            contrasena = getpass.getpass("Contrasena: ")
        except (EOFError, KeyboardInterrupt):
            print("\n[AVISO] Entrada cancelada.")
            pausar()
            return

        if not contrasena:
            print("\n[ERROR] Debes ingresar una contrasena.")
            pausar()
            return

        datos = {
            "grant_type": "password",
            "client_id": KEYCLOAK_CLIENT_ID,
            "username": usuario,
            "password": contrasena,
            "scope": "openid profile email",
        }

        print("\nAutenticando con Keycloak...")
        try:
            respuesta = self.sesion.post(
                TOKEN_ENDPOINT, data=datos, timeout=TIEMPO_ESPERA
            )
        except requests.ConnectionError:
            print(f"\n[ERROR] No se pudo conectar con Keycloak en {KEYCLOAK_URL}.")
            print("Verifica que el contenedor de Keycloak este en ejecucion.")
            pausar()
            return
        except requests.Timeout:
            print("\n[ERROR] Keycloak no respondio a tiempo.")
            pausar()
            return

        if respuesta.status_code != 200:
            self._mostrar_error_keycloak(respuesta)
            pausar()
            return

        self._guardar_tokens(respuesta.json(), usuario)
        print("\n[OK] Sesion iniciada correctamente.")
        print(f"Usuario autenticado: {self.usuario}")
        print(f"El access token expira en {self.segundos_restantes()} segundos.")
        pausar()

    def _guardar_tokens(self, datos: dict[str, Any], usuario: str | None = None) -> None:
        self.access_token = datos.get("access_token")
        self.refresh_token = datos.get("refresh_token")
        self.id_token = datos.get("id_token")
        self.expira_en = time.time() + int(datos.get("expires_in", 300))
        if usuario:
            self.usuario = usuario
        elif self.access_token:
            payload = decodificar_jwt(self.access_token)
            self.usuario = payload.get("preferred_username")

    def _mostrar_error_keycloak(self, respuesta: requests.Response) -> None:
        """Traduce los errores mas comunes del endpoint de token."""
        try:
            cuerpo = respuesta.json()
        except ValueError:
            cuerpo = {}

        error = cuerpo.get("error", "error_desconocido")
        descripcion = cuerpo.get("error_description", "Sin descripcion")

        print(f"\n[ERROR] Keycloak respondio HTTP {respuesta.status_code}")
        print(f"  error: {error}")
        print(f"  detalle: {descripcion}")

        if error == "invalid_grant":
            print("\nPosibles causas: usuario o contrasena incorrectos, o cuenta deshabilitada.")
        elif error == "unauthorized_client":
            print("\nEl cliente no tiene habilitado Direct Access Grants.")
        elif error == "invalid_client":
            print("\nEl client_id configurado no existe en el realm.")

    def renovar_token(self) -> bool:
        """Renueva el access token usando el refresh token. Devuelve True si funciono."""
        if not self.refresh_token:
            return False

        datos = {
            "grant_type": "refresh_token",
            "client_id": KEYCLOAK_CLIENT_ID,
            "refresh_token": self.refresh_token,
        }
        try:
            respuesta = self.sesion.post(
                TOKEN_ENDPOINT, data=datos, timeout=TIEMPO_ESPERA
            )
        except (requests.ConnectionError, requests.Timeout):
            print("\n[ERROR] No se pudo contactar a Keycloak para renovar el token.")
            return False

        if respuesta.status_code != 200:
            print("\n[AVISO] El refresh token ya no es valido. Debes iniciar sesion de nuevo.")
            self.cerrar_sesion_local()
            return False

        self._guardar_tokens(respuesta.json())
        print("\n[INFO] Access token renovado automaticamente.")
        return True

    def cerrar_sesion(self) -> None:
        """Invalida el refresh token en Keycloak y limpia la sesion local."""
        if not self.autenticado and not self.refresh_token:
            print("\n[AVISO] No hay una sesion activa.")
            pausar()
            return

        print("\nCerrando sesion en Keycloak...")
        datos = {
            "client_id": KEYCLOAK_CLIENT_ID,
            "refresh_token": self.refresh_token or "",
        }
        try:
            respuesta = self.sesion.post(
                LOGOUT_ENDPOINT, data=datos, timeout=TIEMPO_ESPERA
            )
            if respuesta.status_code in (200, 204):
                print("[OK] Refresh token invalidado en Keycloak.")
            else:
                print(
                    f"[AVISO] Keycloak respondio HTTP {respuesta.status_code} "
                    "al cerrar la sesion."
                )
                try:
                    imprimir_json(respuesta.json())
                except ValueError:
                    pass
        except (requests.ConnectionError, requests.Timeout):
            print("[AVISO] No se pudo contactar a Keycloak; se limpiara la sesion local.")
        finally:
            self.cerrar_sesion_local()
            print("[OK] Sesion local finalizada. Los tokens fueron eliminados.")
        pausar()

    # ------------------------------ Consultas API --------------------------
    def _token_vigente(self) -> bool:
        """Garantiza un access token valido, renovandolo si esta por expirar."""
        if not self.access_token:
            return False
        if self.segundos_restantes() > 10:
            return True
        return self.renovar_token()

    def ver_informacion_token(self) -> None:
        """Muestra los datos y roles extraidos del access token actual."""
        if not self.autenticado:
            print("\n[AVISO] Primero debes iniciar sesion.")
            pausar()
            return
        if not self._token_vigente():
            print("\n[AVISO] La sesion expiro. Inicia sesion nuevamente.")
            pausar()
            return

        payload = decodificar_jwt(self.access_token or "")
        roles = (payload.get("realm_access") or {}).get("roles") or []

        print(f"\n{SEPARADOR}")
        print("INFORMACION DEL TOKEN ACTUAL")
        print(SEPARADOR)
        print(f"Usuario (preferred_username): {payload.get('preferred_username', 'N/D')}")
        print(f"Nombre completo:              {payload.get('name', 'N/D')}")
        print(f"Correo electronico:           {payload.get('email', 'N/D')}")
        print(f"Cliente (azp):                {payload.get('azp', 'N/D')}")
        print(f"Emisor (iss):                 {payload.get('iss', 'N/D')}")
        print(f"ID de sesion (sid):           {payload.get('sid', 'N/D')}")
        print(f"Emitido el:                   {formatear_fecha(payload.get('iat'))}")
        print(f"Expira el:                    {formatear_fecha(payload.get('exp'))}")
        print(f"Tiempo restante:              {self.segundos_restantes()} segundos")
        print(SUBRAYADO)
        print("Roles de realm (realm_access.roles):")
        if roles:
            for rol in roles:
                print(f"  - {rol}")
        else:
            print("  (el token no contiene roles)")
        print(SEPARADOR)

        print("\nPayload completo del access token:")
        imprimir_json(payload)
        pausar()

    def probar_ruta(self, ruta: str, descripcion: str, requiere_token: bool = True) -> None:
        """Hace GET a una ruta de la API y muestra el codigo HTTP y el cuerpo."""
        url = f"{API_URL}{ruta}"
        print(f"\n{SUBRAYADO}")
        print(f"GET {url}")
        print(f"{descripcion}")
        print(SUBRAYADO)

        encabezados: dict[str, str] = {}
        if requiere_token:
            if not self.autenticado:
                print("[AVISO] Primero debes iniciar sesion.")
                pausar()
                return
            if not self._token_vigente():
                print("[AVISO] La sesion expiro. Inicia sesion nuevamente.")
                pausar()
                return
            encabezados["Authorization"] = f"Bearer {self.access_token}"

        try:
            respuesta = self.sesion.get(url, headers=encabezados, timeout=TIEMPO_ESPERA)
        except requests.ConnectionError:
            print(f"[ERROR] No se pudo conectar con la API en {API_URL}.")
            pausar()
            return
        except requests.Timeout:
            print("[ERROR] La API no respondio a tiempo.")
            pausar()
            return

        # Si el token fue rechazado, se intenta renovar una vez y reintentar.
        if respuesta.status_code == 401 and requiere_token and self.renovar_token():
            encabezados["Authorization"] = f"Bearer {self.access_token}"
            try:
                respuesta = self.sesion.get(
                    url, headers=encabezados, timeout=TIEMPO_ESPERA
                )
            except (requests.ConnectionError, requests.Timeout):
                print("[ERROR] No se pudo reintentar la peticion a la API.")
                pausar()
                return

        print(f"Codigo HTTP: {respuesta.status_code} {respuesta.reason}")

        try:
            cuerpo = respuesta.json()
        except ValueError:
            print("Respuesta (texto plano):")
            print(respuesta.text or "(cuerpo vacio)")
        else:
            print("Respuesta (JSON):")
            imprimir_json(cuerpo)

        if respuesta.status_code == 401:
            print("\n[NOTA] HTTP 401: token ausente, invalido o expirado.")
        elif respuesta.status_code == 403:
            print("\n[NOTA] HTTP 403: autenticado, pero sin el rol requerido.")
        elif respuesta.status_code == 200:
            print("\n[NOTA] HTTP 200: peticion autorizada correctamente.")
        pausar()

    # -------------------------------- Menu ---------------------------------
    def mostrar_menu(self) -> None:
        estado = "SESION ACTIVA" if self.autenticado else "SIN SESION"
        print(f"\n{SEPARADOR}")
        print("  CLIENTE CLI - KEYCLOAK + FASTAPI (OAuth 2.0 / OIDC / JWT)")
        print(SEPARADOR)
        print(f"  Keycloak : {KEYCLOAK_URL}  (realm: {KEYCLOAK_REALM})")
        print(f"  API      : {API_URL}")
        print(f"  Cliente  : {KEYCLOAK_CLIENT_ID}")
        print(f"  Estado   : {estado}")
        if self.autenticado:
            print(f"  Usuario  : {self.usuario}  (token expira en {self.segundos_restantes()} s)")
        print(SUBRAYADO)
        print("  1. Iniciar sesion")
        print("  2. Ver informacion y roles del token")
        print("  3. Probar ruta publica     GET /publico")
        print("  4. Probar ruta de perfil   GET /perfil   (usuario o admin)")
        print("  5. Probar ruta de admin    GET /admin    (solo admin)")
        print("  6. Cerrar sesion")
        print("  7. Salir")
        print(SEPARADOR)

    def ejecutar(self) -> None:
        while True:
            self.mostrar_menu()
            opcion = input("Selecciona una opcion (1-7): ").strip()

            if opcion == "1":
                self.iniciar_sesion()
            elif opcion == "2":
                self.ver_informacion_token()
            elif opcion == "3":
                self.probar_ruta(
                    "/publico",
                    "Ruta publica: no requiere autenticacion.",
                    requiere_token=False,
                )
            elif opcion == "4":
                self.probar_ruta(
                    "/perfil",
                    "Ruta protegida: requiere rol 'usuario' o 'admin'.",
                )
            elif opcion == "5":
                self.probar_ruta(
                    "/admin",
                    "Ruta protegida: requiere rol 'admin'.",
                )
            elif opcion == "6":
                self.cerrar_sesion()
            elif opcion == "7":
                if self.autenticado:
                    print("\n[INFO] Aun tienes una sesion activa. Cerrando por seguridad...")
                    datos = {
                        "client_id": KEYCLOAK_CLIENT_ID,
                        "refresh_token": self.refresh_token or "",
                    }
                    try:
                        self.sesion.post(
                            LOGOUT_ENDPOINT, data=datos, timeout=TIEMPO_ESPERA
                        )
                    except (requests.ConnectionError, requests.Timeout):
                        pass
                    self.cerrar_sesion_local()
                print("\nHasta pronto.\n")
                return
            else:
                print("\n[ERROR] Opcion invalida. Ingresa un numero del 1 al 7.")
                time.sleep(1)


def main() -> int:
    print("\nIniciando cliente CLI...")
    print("Verificando configuracion:")
    print(f"  KEYCLOAK_URL = {KEYCLOAK_URL}")
    print(f"  KEYCLOAK_REALM = {KEYCLOAK_REALM}")
    print(f"  KEYCLOAK_CLIENT_ID = {KEYCLOAK_CLIENT_ID}")
    print(f"  API_URL = {API_URL}")

    try:
        ClienteCLI().ejecutar()
    except KeyboardInterrupt:
        print("\n\nEjecucion interrumpida por el usuario.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
