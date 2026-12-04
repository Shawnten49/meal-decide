from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from database import init_db, is_cloudflare_runtime
from routers import admin, cooking, takeout


BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "public"
CLOUDFLARE_RUNTIME = is_cloudflare_runtime()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not is_cloudflare_runtime():
        init_db()
    yield


app = FastAPI(
    title="今天吃啥",
    description="降低今天吃什么决策成本的轻量 Web 应用",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(cooking.router)
app.include_router(takeout.router)
app.include_router(admin.router)
if not CLOUDFLARE_RUNTIME:
    app.mount(
        "/static",
        StaticFiles(directory=FRONTEND_DIR / "static"),
        name="static",
    )


def frontend_response(filename: str) -> Response:
    if CLOUDFLARE_RUNTIME:
        return HTMLResponse(
            "Static asset not found. Check Cloudflare Workers Static Assets.",
            status_code=404,
        )
    return FileResponse(FRONTEND_DIR / filename)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def index(request: Request):
    return frontend_response("index.html")


@app.get("/admin", response_class=HTMLResponse, include_in_schema=False)
@app.get("/admin/", response_class=HTMLResponse, include_in_schema=False)
async def admin_page(request: Request):
    return frontend_response("admin/index.html")


@app.get("/health", tags=["system"])
async def health_check():
    return {"status": "ok"}


@app.get("/api/ping", tags=["system"])
async def ping(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"status": "ok"}


@app.get("/favicon.ico", include_in_schema=False)
@app.get("/favicon.svg", include_in_schema=False)
async def favicon():
    if CLOUDFLARE_RUNTIME:
        return HTMLResponse(status_code=404)
    return FileResponse(
        FRONTEND_DIR / "favicon.svg",
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )


try:
    import asgi
except ImportError:
    try:
        from workers import asgi
    except ImportError:
        asgi = None


async def on_fetch(request, env):
    if asgi is None:
        raise RuntimeError(
            "Cloudflare Python Workers runtime is not available in this environment"
        )

    cloudflare_fetch = getattr(asgi, "fetch", None)
    if callable(cloudflare_fetch):
        return await cloudflare_fetch(app, request, env)

    entrypoint_factory = getattr(asgi, "entrypoint", None)
    if callable(entrypoint_factory):
        worker = entrypoint_factory(app)
        worker_fetch = getattr(worker, "fetch", None)
        if callable(worker_fetch):
            return await worker_fetch(request, env)

    raise RuntimeError("The installed Cloudflare ASGI runtime has no fetch entrypoint")


if asgi is not None:
    entrypoint_factory = getattr(asgi, "entrypoint", None)
    if callable(entrypoint_factory):
        Default = entrypoint_factory(app)
