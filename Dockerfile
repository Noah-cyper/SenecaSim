# SenecaSim backend image.
# Multi-stage: build the React HMI, then run FastAPI (which also serves the
# built UI at /) + the real Modbus TCP server. The engine and protocol adapters
# live in the same process; external comms stay OFF until explicitly enabled.

# ---- stage 1: build the frontend (HMI) ------------------------------------ #
FROM node:20-slim AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# Same-origin API/WS by default (works behind the Cloudflare Worker route).
RUN npm run build

# ---- stage 2: python runtime ---------------------------------------------- #
FROM python:3.11-slim AS runtime
WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    SENECASIM_HOST=0.0.0.0 \
    SENECASIM_PORT=8000

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# backend + engine + protocols + device profiles + docs (registry)
COPY core/ ./core/
COPY backend/ ./backend/
COPY protocols/ ./protocols/
COPY devices/ ./devices/
COPY projects/ ./projects/
COPY docs/device_registry.json ./docs/device_registry.json
COPY pyproject.toml ./
# built HMI served by FastAPI StaticFiles mount at /
COPY --from=ui /ui/dist ./frontend/dist

# 8000 = HTTP API + WebSocket + HMI ; 5020 = real Modbus TCP server
EXPOSE 8000 5020

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health').status==200 else 1)"

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
