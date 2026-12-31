FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY backend/requirements.txt backend/
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY gradevision_core gradevision_core
COPY backend backend
COPY frontend frontend

# La base SQLite (solo si no se define DATABASE_URL) va en /app/datos
RUN useradd --create-home app && mkdir datos && chown app datos
USER app
VOLUME /app/datos

ENV PYTHONPATH=/app:/app/backend PORT=8000
EXPOSE 8000
HEALTHCHECK CMD python -c "import os,urllib.request as u; u.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health')"

# Un solo proceso: el límite de intentos de ingreso se cuenta en memoria
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*'"]
