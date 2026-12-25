from fastapi import FastAPI

from factory.config.settings import Settings

app = FastAPI(title=Settings().app_name)


@app.get("/healthz")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz")
def ready() -> dict[str, str]:
    # Configuration is validated at startup. No external services are required yet.
    return {"status": "ready"}
