from fastapi import FastAPI, Response

from factory.api.jobs import router
from factory.api.ledger import router as ledger_router
from factory.api.model_status import ModelStatus, inspect_model
from factory.api.reviews import router as reviews_router
from factory.api.tasks import router as tasks_router
from factory.api.workflows import router as workflow_router
from factory.config.settings import Settings
from factory.database import lifespan

settings = Settings()
app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.include_router(router)
app.include_router(tasks_router)
app.include_router(reviews_router)
app.include_router(workflow_router)
app.include_router(ledger_router)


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
