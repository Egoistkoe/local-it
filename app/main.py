from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.db import init_db
from app.routers import assets, auth, gmp, ledgers, ops, reports, settings


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="local-it IT 资产管理系统", version="2.1.0", lifespan=lifespan)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
V2_INDEX = STATIC_DIR / "v2" / "index.html"

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Register modular routers (84 API endpoints preserved 1:1)
app.include_router(auth.router, tags=["auth"])
app.include_router(assets.router, tags=["assets"])
app.include_router(gmp.router, tags=["gmp"])
app.include_router(ledgers.router, tags=["ledgers"])
app.include_router(ops.router, tags=["ops"])
app.include_router(reports.router, tags=["reports"])
app.include_router(settings.router, tags=["settings"])


@app.get("/")
async def index():
    """Serve unified Vue 3 + Naive UI + vxe-table application."""
    return FileResponse(
        V2_INDEX,
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "app": "local-it",
        "version": "2.1.0",
        "ui_v2_ready": V2_INDEX.exists(),
    }
