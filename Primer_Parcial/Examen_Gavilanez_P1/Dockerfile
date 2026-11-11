# Imagen base de Python
FROM python:3.12-slim

# Muestra los print al instante en los logs
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Instala la dependencia: websockets e hilos
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Solo el servidor va en Docker; los clientes corren en VS Code
COPY servidor.py .

CMD ["python", "servidor.py"]