FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml .
COPY factory factory
RUN pip install --no-cache-dir . && useradd --uid 10001 --no-create-home factory
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "factory.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
