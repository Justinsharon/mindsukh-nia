# MindSukh: one container on Cloud Run. Stage 1 builds the web app; stage 2 runs FastAPI + ADK (Nia).
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 STATIC_DIR=/app/web/dist PORT=8080
WORKDIR /app/server
COPY server/requirements.txt ./
RUN pip install -r requirements.txt
COPY server/ ./
COPY --from=web /web/dist /app/web/dist
EXPOSE 8080
CMD exec uvicorn main:app --host 0.0.0.0 --port ${PORT} --ws-ping-interval 20 --ws-ping-timeout 30 --timeout-keep-alive 75
