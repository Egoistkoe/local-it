from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, Response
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

_FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<polygon points="0,0 50,0 64,14 64,64 0,64" fill="#fffa00"/>'
    '<rect x="6" y="6" width="52" height="52" fill="none" stroke="#141414" stroke-width="3"/>'
    '<text x="32" y="42" text-anchor="middle" font-family="monospace" font-weight="900" font-size="28" fill="#141414">IT</text>'
    "</svg>"
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Register modular routers
app.include_router(auth.router, tags=["auth"])
app.include_router(assets.router, tags=["assets"])
app.include_router(gmp.router, tags=["gmp"])
app.include_router(ledgers.router, tags=["ledgers"])
app.include_router(ops.router, tags=["ops"])
app.include_router(reports.router, tags=["reports"])
app.include_router(settings.router, tags=["settings"])


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(
        content=_FAVICON_SVG,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/")
def index():
    """Serve unified Vue 3 + Naive UI + vxe-table application."""
    return FileResponse(
        V2_INDEX,
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "app": "local-it",
        "version": "2.1.0",
        "ui_v2_ready": V2_INDEX.exists(),
    }
