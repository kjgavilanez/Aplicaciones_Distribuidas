
# Cliente de chat en tiempo real con WebSockets (asyncio).
# La corrutina recibir muestra los mensajes que llegan del servidor.
# La corrutina enviar lee el teclado y envía los mensajes.
# Ambas corren a la vez con asyncio, por lo que se puede escribir y recibir sin esperar turnos.

from __future__ import annotations

import asyncio
import os
import sys
import threading
from collections.abc import AsyncIterator
from typing import Final

from websockets.asyncio.client import ClientConnection, connect 
from websockets.exceptions import ConnectionClosed, InvalidHandshake

# El servidor corre en Docker con el puerto 8765 publicado en el anfitrión,
# por eso desde VS Code nos conectamos a localhost.
URI: Final[str] = os.getenv("WS_URL", "ws://localhost:8765")
MAX_INTENTOS: Final[int] = 5
ESPERA_REINTENTO_S: Final[float] = 1.0


async def lineas_teclado() -> AsyncIterator[str]:
    #Entrega las líneas escritas en el teclado sin bloquear el event loop 
    loop = asyncio.get_running_loop()
    cola: asyncio.Queue[str | None] = asyncio.Queue()

    def leer() -> None:
        # Hilo auxiliar: único punto bloqueante (readline) 
        try:
            while True:
                linea = sys.stdin.readline()
                if not linea:  # EOF
                    loop.call_soon_threadsafe(cola.put_nowait, None)
                    return
                loop.call_soon_threadsafe(cola.put_nowait, linea)
        except RuntimeError:
            pass  # El event loop ya se cerró: el programa está terminando

    # daemon=True: este hilo no impide que el programa termine.
    threading.Thread(target=leer, name="teclado", daemon=True).start()

    while True:
        linea = await cola.get()
        if linea is None:
            return
        yield linea.strip()


async def conectar() -> ClientConnection:
    # Conecta con el servidor, reintentando si todavía no está listo 
    for intento in range(1, MAX_INTENTOS + 1):
        try:
            return await connect(URI)
        except (OSError, InvalidHandshake) as error:
            print(f"[!] Intento {intento}/{MAX_INTENTOS} fallido: {error}", flush=True)
            await asyncio.sleep(ESPERA_REINTENTO_S)
    raise ConnectionError(f"No se pudo conectar a {URI}")


async def recibir(conexion: ClientConnection) -> None:
    # Muestra cada mensaje que llega del servidor 
    async for mensaje in conexion:
        print(mensaje, flush=True)


async def enviar(conexion: ClientConnection) -> None:
    # Lee el teclado y envía cada línea al servidor 
    async for texto in lineas_teclado():
        if not texto:
            continue
        if texto.lower() in {"/salir", "/exit"}:
            return
        await conexion.send(texto)


async def main() -> None:
    conexion = await conectar()
    print(f"Conectado a {URI}. Escribe y pulsa Enter (/salir).", flush=True)

    tareas = {asyncio.create_task(recibir(conexion)), asyncio.create_task(enviar(conexion))}
    try:
        # Esperamos a que termine la primera: el usuario sale o se cae el servidor.
        hechas, pendientes = await asyncio.wait(tareas, return_when=asyncio.FIRST_COMPLETED)
        for tarea in pendientes:
            tarea.cancel()
        await asyncio.gather(*pendientes, return_exceptions=True)
        for tarea in hechas:
            tarea.result()  # Propaga excepciones reales (p. ej. ConnectionClosed)
        print("[!] Conexión finalizada.", flush=True)
    except ConnectionClosed:
        print("[!] Conexión cerrada por el servidor.", flush=True)
    finally:
        await conexion.close()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except ConnectionError as error:
        print(error, flush=True)
    except KeyboardInterrupt:
        print("\nCliente finalizado.", flush=True)
    finally:
        # Salida inmediata: evita que el hilo del teclado, bloqueado en
        # readline, cause errores al cerrar el intérprete.
        sys.stdout.flush()
        os._exit(0)