FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --include=dev --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv/bilikiflight/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app/ ./app/
COPY backend/alembic/ ./alembic/
COPY backend/alembic.ini backend/hosted_web.py ./
COPY --from=frontend /build/dist /srv/bilikiflight/frontend/dist
EXPOSE 10000
CMD ["sh", "-c", "exec python -m uvicorn hosted_web:app --host 0.0.0.0 --port \"${PORT:-10000}\" --workers 1"]
