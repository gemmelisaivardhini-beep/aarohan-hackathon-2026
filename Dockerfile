FROM node:24.6.0-bookworm-slim AS web
WORKDIR /web
COPY package*.json tsconfig.json vite.config.js index.html ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY src src
RUN npm run build

FROM python:3.12.11-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ATLAS_HOME=/srv/state
WORKDIR /srv
RUN groupadd --gid 11001 atlas && useradd -m --uid 11001 --gid atlas atlas && mkdir /srv/state /snapshots && chown atlas /srv/state /snapshots
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server server
COPY --from=web /web/dist dist
USER atlas
CMD ["python","-m","uvicorn","server.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
