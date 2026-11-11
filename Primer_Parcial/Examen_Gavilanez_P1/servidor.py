
# Servidor de chat en tiempo real con WebSockets (asyncio).
# server crea una corrutina manejar_cliente por cada cliente conectado.
# Todas corren concurrentemente en un unico hilo gracias a asyncio, por lo que ninguna bloquea a las demas

from __future__ import annotations

import asyncio
import os
import sys
import threading
from collections.abc import AsyncIterator
from typing import Final

from websockets.asyncio.server import ServerConnection, broadcast, serve
from websockets.exceptions import ConnectionClosed

# "0.0.0.0" = escuchar en todas las interfaces. Dentro de Docker, "localhost"
# sería inaccesible desde fuera del contenedor.
HOST: Final[str] = os.getenv("WS_HOST", "0.0.0.0")
PORT: Final[int] = int(os.getenv("WS_PORT", "8765"))

# Clientes conectados: {número de cliente: conexión}.
# No requiere candado: asyncio ejecuta todo en un solo hilo.
clientes: dict[int, ServerConnection] = {}


def asignar_numero(conexion: ServerConnection) -> int:
    # Asigna el menor número libre (1, 2, ...) y registra la conexión.
    numero = 1
    while numero in clientes:
        numero += 1
    clientes[numero] = conexion
    return numero


def difundir(texto: str, excluir: int | None = None) -> None:
    # Envía `texto` a todos los clientes, salvo a `excluir` (el emisor).
    destinos = [c for n, c in clientes.items() if n != excluir]
    # broadcast no bloquea y omite las conexiones ya cerradas.
    broadcast(destinos, texto)


async def lineas_teclado() -> AsyncIterator[str]:
    #Lee la entrada estándar desde un hilo sin bloquear el event loop
    loop = asyncio.get_running_loop()
    cola: asyncio.Queue[str | None] = asyncio.Queue()

    def leer() -> None:
        # Hilo auxiliar: `readline` es la única operación bloqueante
        try:
            while True:
                linea = sys.stdin.readline()
                if not linea:
                    loop.call_soon_threadsafe(cola.put_nowait, None)
                    return
                loop.call_soon_threadsafe(cola.put_nowait, linea)
        except RuntimeError:
            # El event loop ya terminó mientras el contenedor se cerraba.
            return

    threading.Thread(target=leer, name="teclado-servidor", daemon=True).start()

    while True:
        linea = await cola.get()
        if linea is None:
            return
        texto = linea.strip()
        if texto:
            yield texto


async def manejar_cliente(conexion: ServerConnection) -> None:
    # Se ejecuta una vez por cada cliente conectado
    numero = asignar_numero(conexion)
    nombre = f"CLIENTE {numero}"
    print(f"[+] {nombre} conectado desde {conexion.remote_address}", flush=True)

    try:
        await conexion.send(f"[SERVIDOR]: Bienvenido, eres {nombre}")
        difundir(f"[SERVIDOR]: {nombre} se ha unido al chat", excluir=numero)

        # Itera hasta que el cliente se desconecte.
        async for mensaje in conexion:
            if isinstance(mensaje, bytes):
                mensaje = mensaje.decode(errors="replace")
            linea = f"[{nombre}]: {mensaje}"
            print(linea, flush=True)          # Se muestra en el servidor
            difundir(linea, excluir=numero)   # Se reenvía a los demás
    except ConnectionClosed:
        pass  # Desconexión abrupta: no es un error del servidor
    finally:
        # Siempre se limpia el registro, haya o no error.
        clientes.pop(numero, None)
        print(f"[-] {nombre} desconectado", flush=True)
        difundir(f"[SERVIDOR]: {nombre} ha salido del chat")


async def leer_consola() -> None:
    # Envia a todos los clientes lo que se escriba en la terminal del servidor
    try:
        async for texto in lineas_teclado():
            if not clientes:
                print("[!] No hay clientes conectados", flush=True)
                continue
            difundir(f"[SERVIDOR]: {texto}")
    except (OSError, ValueError, NotImplementedError):
        # stdin no disponible (por ejemplo, contenedor sin tty).
        print("[i] Sin entrada de teclado; modo solo retransmisión", flush=True)


async def main() -> None:
    async with serve(manejar_cliente, HOST, PORT) as servidor:
        print(f"Servidor de chat escuchando en ws://{HOST}:{PORT}", flush=True)
        await leer_consola()
        # Si la consola termina (EOF), el servidor sigue atendiendo clientes.
        await servidor.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nServidor detenido.", flush=True)