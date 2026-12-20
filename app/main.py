from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.api import router
from app.config import get_settings
from app.db import initialize_database

BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    initialize_database()
    yield


app = FastAPI(
    title="Recovr",
    description="Lost-and-found reporting with OpenCV-powered image matching.",
    version="0.1.0",
    lifespan=lifespan,
)

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
upload_dir = get_settings().upload_dir
upload_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

app.include_router(router, prefix="/api")
app.include_router(router, prefix="/api/v1")


@app.middleware("http")
async def prevent_private_caching(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "private, no-store"
    return response


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    versions = {
        name: (BASE_DIR / "static" / name).stat().st_mtime_ns
        for name in ("app.js", "styles.css")
    }
    return templates.TemplateResponse(
        request, "index.html", {"versions": versions}, headers={"Cache-Control": "no-cache"}
    )
