# The interface is built to static files, which the server then serves.
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY web/ ./
RUN npm run build

FROM python:3.13-slim
LABEL org.opencontainers.image.source="https://github.com/ichMaster/clio-docs"
COPY --from=ghcr.io/astral-sh/uv:0.10.5 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH"
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY server/ server/
COPY --from=web /web/dist web/dist

# The user with id 1000 owns the data directory on the server.
RUN useradd --uid 1000 --user-group --create-home clio && mkdir /data && chown 1000:1000 /data
USER 1000:1000
VOLUME /data
EXPOSE 8220 8221
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8220/health', timeout=4)"]
# Port 8220 must be published only on the server's 127.0.0.1, where the reverse proxy connects.
# Port 8221 is open only with CLIO_HOME_URL and may be published in the home network.
CMD ["python", "-m", "server", "--host", "0.0.0.0", "--port", "8220", "--behind-proxy"]
