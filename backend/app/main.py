import os
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError
from .config import settings
from .db import Base, engine
from . import migrate
from . import models  # noqa: F401  (register tables)
from .routers import applications, credentials, folders, llm, runs, test_cases
from .runner import worker

app = FastAPI(title="QA Studio")
for r in (applications, credentials, folders, test_cases, llm, runs):
    app.include_router(r.router)

@app.exception_handler(IntegrityError)
async def integrity_error(_: Request, exc: IntegrityError):
    # e.g. deleting an application/test case that past runs still reference
    return JSONResponse(status_code=409, content={"detail": "Conflict: record is referenced by other data"})

@app.on_event("startup")
async def startup():
    Base.metadata.create_all(engine)  # replaced by Alembic in milestone 7
    migrate.run(engine)
    worker.start()  # also creates the screenshot dir

@app.on_event("shutdown")
async def shutdown():
    await worker.stop()

os.makedirs(worker.screenshot_root(), exist_ok=True)
app.mount(worker.SCREENSHOT_URL, StaticFiles(directory=worker.screenshot_root()), name="screenshots")

@app.get("/health")
async def health():
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            ollama_ok = (await c.get(f"{settings.ollama_url}/api/tags")).status_code == 200
    except httpx.HTTPError:
        ollama_ok = False
    return {"ok": True, "ollama": ollama_ok}

# Built frontend at / (mounted last so /api, /health and /screenshots win). Hash routing, no fallback needed.
_static = settings.static_dir or os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
if os.path.isdir(_static):
    app.mount("/", StaticFiles(directory=_static, html=True), name="frontend")
