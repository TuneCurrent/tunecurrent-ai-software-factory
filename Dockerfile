FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS deps
COPY deploy/runtime.lock .
RUN pip install --no-cache-dir --prefix=/runtime -r runtime.lock

FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
COPY --from=deps /runtime /usr/local
ENV PYTHONPATH=/app PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /tmp
COPY factory /app/factory
COPY scripts /app/scripts
COPY --chown=10001:10001 frontend/dist /app/ui
RUN useradd --uid 10001 --home-dir /tmp --no-create-home factory
USER 10001:10001
EXPOSE 8000
CMD ["python","-m","scripts.runtime","api"]
