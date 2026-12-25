from fastapi import FastAPI, Response

from factory.api.model_status import ModelStatus, inspect_model
from factory.config.settings import Settings

settings = Settings()
app = FastAPI(title=settings.app_name)


@app.get("/healthz")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz")
def ready() -> dict[str, str]:
    # Configuration is validated at startup. No external services are required yet.
    return {"status": "ready"}


@app.get("/api/system/model-status", response_model_exclude_none=True)
async def model_status(response: Response) -> ModelStatus:
    response.headers["Cache-Control"] = "no-store"
    return await inspect_model(settings)
