from contextlib import asynccontextmanager
from pathlib import Path
import json
import logging
import os
import sqlite3

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.body_limit import RequestBodyLimitMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .middleware import RequestLimitsMiddleware
from .seed import initialize
from .tickets import router as tickets_router
from .users import router as users_router


@asynccontextmanager
async def lifespan(app):
    initialize()
    yield


app = FastAPI(title="Helpdesk", version=__version__, lifespan=lifespan)
allowed_hosts = [host.strip() for host in os.environ.get("HELPDESK_ALLOWED_HOSTS", "127.0.0.1,localhost,::1").split(",") if host.strip()]
allowed_hosts = ["[::1]" if host == "::1" else host for host in allowed_hosts]
if not allowed_hosts or "*" in allowed_hosts:
    raise RuntimeError("HELPDESK_ALLOWED_HOSTS must list explicit hosts")
app.add_middleware(RequestBodyLimitMiddleware, max_body_size=65536)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts, www_redirect=False)
app.add_middleware(RequestLimitsMiddleware)
app.include_router(users_router)
app.include_router(tickets_router)
static_directory = Path(__file__).resolve().parent.parent / "static"
app.mount("/static", StaticFiles(directory=static_directory, check_dir=False), name="static")


@app.exception_handler(sqlite3.Error)
async def database_error(request, exc):
    logging.getLogger(__name__).error("Database operation failed", exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "Database operation failed"})


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    errors = [{key: error[key] for key in ("loc", "msg", "type")} for error in exc.errors()]
    return Response(json.dumps({"detail": errors}, ensure_ascii=True, allow_nan=False),
                    status_code=422, media_type="application/json")


@app.exception_handler(Exception)
async def unexpected_error(request, exc):
    logging.getLogger(__name__).error("Request failed", exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "Request failed"})


@app.get("/api/health")
def health():
    return {"status": "ok", "version": __version__}


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(static_directory / "index.html")
