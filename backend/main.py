import asyncio
import contextlib
import logging
import secrets

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.core.config import settings
from app.core.database import SessionLocal, engine
from app.core.observability import BodyLimit, RequestContext, configure_logging, render_metrics
from app.engine.jobs import start_workers
from app.models import Base
from app.routers import auth, companies, firm, insights, integrations, portfolio, sso, workflow

VERSION = "1.0.0"
configure_logging()
logger = logging.getLogger("venturelens")


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    # Postgres is migrated with Alembic. The SQLite dev database is simply created.
    if engine.dialect.name == "sqlite":
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
    if settings.OIDC_ISSUER and not settings.sso_enabled:
        logger.warning("Single sign-on is off: set the OIDC client id and secret, and ALLOW_SIGNUP=false")
    if settings.SEED_DEMO:
        from app.seed import seed_demo

        await seed_demo()
    tasks = start_workers() if settings.RUN_WORKER else []
    yield
    for task in tasks:
        task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(
    title="VentureLens AI API", version=VERSION, lifespan=lifespan,
    docs_url=None if settings.is_production else "/api/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/api/openapi.json",
)
# Added first, so it sits inside RequestContext and refusals are still logged. The extra
# megabyte is for multipart framing around the largest allowed file.
app.add_middleware(BodyLimit, max_bytes=(settings.MAX_UPLOAD_MB + 1) * 1024 * 1024)
app.add_middleware(RequestContext)

for module in (auth, sso, firm, companies, workflow, portfolio, integrations, insights):
    app.include_router(module.router, prefix="/api/v1")


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError):
    # Say where and why, but never repeat what was sent: it may be a password, or a number
    # such as Infinity that cannot be written back as JSON.
    detail = [{"type": e["type"], "loc": e["loc"], "msg": e["msg"]} for e in error.errors()]
    return JSONResponse({"detail": detail}, status_code=422)


@app.exception_handler(StaleDataError)
async def stale_write(request: Request, error: StaleDataError):
    return JSONResponse({"detail": "Someone else changed this. Reload and try again."}, status_code=409)


@app.exception_handler(IntegrityError)
async def conflicting_write(request: Request, error: IntegrityError):
    # Two requests passed the same check at once; the database let only one through.
    logger.warning("Write refused by a database constraint", exc_info=error)
    return JSONResponse({"detail": "That already exists or has just changed. Reload and try again."}, status_code=409)


@app.exception_handler(DBAPIError)
async def unstorable_value(request: Request, error: DBAPIError):
    # SQLSTATE class 22 is bad data, such as a NUL byte or a number out of range.
    if str(getattr(error.orig, "sqlstate", "")).startswith("22"):
        return JSONResponse({"detail": "That contains a character or number that cannot be stored."},
                            status_code=422)
    return await unexpected(request, error)


@app.exception_handler(Exception)
async def unexpected(request: Request, error: Exception):
    request_id = getattr(request.state, "request_id", None)
    logger.error("Unhandled error", exc_info=error, extra={"fields": {"request_id": request_id}})
    # Nothing about the failure leaves the server; the id links this reply to the log line.
    # The server hangs up after a crash. Say so, or the web proxy reuses a dead connection.
    return JSONResponse({"detail": "Something went wrong.", "request_id": request_id}, status_code=500,
                        headers={"connection": "close"})


@app.get("/api/health")
async def live():
    return {"status": "ok", "version": VERSION}


@app.get("/api/ready")
async def ready():
    try:
        async with SessionLocal() as db:
            await db.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Readiness check failed")
        raise HTTPException(503, "Database unavailable") from None
    return {"status": "ready"}


@app.get("/api/metrics", include_in_schema=False)
async def metrics(request: Request):
    expected = settings.METRICS_TOKEN
    supplied = request.headers.get("authorization", "")
    if not expected or not secrets.compare_digest(supplied.encode(), f"Bearer {expected}".encode()):
        raise HTTPException(404)
    return PlainTextResponse(render_metrics())
