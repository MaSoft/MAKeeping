FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

WORKDIR /app
# Versiones fijadas (constraints.txt): la imagen instala exactamente lo probado, no lo último publicado.
COPY requirements.txt constraints.txt .
RUN pip install -r requirements.txt -c constraints.txt

COPY app ./app
COPY migrations ./migrations
COPY scripts ./scripts
COPY alembic.ini .

# Sin privilegios: el proceso no puede tocar el sistema del contenedor.
RUN useradd -m -u 1000 makeeping && mkdir -p /app/almacen && chown -R makeeping:makeeping /app
USER makeeping

EXPOSE 8000
# --proxy-headers: la IP real la da Caddy (el único que llega a este puerto, que no se publica fuera).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", "--proxy-headers", "--forwarded-allow-ips", "*"]
