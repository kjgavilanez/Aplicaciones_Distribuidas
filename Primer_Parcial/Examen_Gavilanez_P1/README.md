# Chat en tiempo real con Python, WebSockets y Docker
Chat con un servidor en Docker y dos clientes en las terminales de VS Code.
Todos pueden escribir y recibir mensajes a la vez, sin turnos.

## Arquitectura

- **Servidor** (`servidor.py`): WebSockets con `asyncio`. Una corrutina por
  cliente conectado, todas concurrentes. Un hilo auxiliar lee la terminal del
  servidor sin bloquear las conexiones. Retransmite cada mensaje a los demás
  con las etiquetas CLIENTE n y SERVIDOR.
- **Cliente** (`cliente.py`): dos corrutinas simultáneas, una recibe y otra
  envía, además de un hilo auxiliar para leer el teclado, por lo que escribir
  no bloquea la recepción.
- **Docker**: solo el servidor; el puerto 8765 se publica en el anfitrión.

## Ejecución
### 1. Instalar dependencias para los clientes (una sola vez)
```bash
pip install -r requirements.txt
```
### 2. Iniciar el servidor en Docker
```bash
docker compose up -d --build
```
Verificar que esté activo:

```bash
docker ps
docker logs ws-server
```

### 3. Cliente 1: Abrir una terminal de VS Code
```bash
python cliente.py
```

### 4. Cliente 2: Abrir una segunda terminal de VS Code

```bash
python cliente.py
```
Al conectarse, cada cliente recibe un número automáticamente. Escribe mensajes
en cualquiera de las dos terminales y pulsa `Enter`; el otro cliente recibirá
el mensaje sin esperar su turno.

### 5. Escribir desde el servidor
En una tercera terminal de VS Code, adjunta la entrada del contenedor:

```bash
docker attach --detach-keys="ctrl-x" ws-server
```
Escribe y pulsa `Enter`. Ambos clientes recibirán el mensaje con la etiqueta
`[SERVIDOR]`. Para salir de la vista del contenedor sin detenerlo: `Ctrl+X`.

## Pruebas

1. Servidor iniciado en Docker (`docker ps` muestra `ws-server` en `Up`).
2. Cliente 1 conectado: recibe `[SERVIDOR]: Bienvenido, eres CLIENTE 1`.
3. Cliente 2 conectado: Cliente 1 recibe aviso de que se unió.
4. Un mensaje de Cliente 1 llega a Cliente 2 y uno de Cliente 2 llega a
   Cliente 1.
5. Un mensaje escrito desde el servidor llega a ambos clientes.
6. Se puede escribir en las tres terminales sin esperar turnos.

## Salir
- Cliente: escribe `/salir` o pulsa `Ctrl+C`.
- Detener el servidor: `docker compose down`.