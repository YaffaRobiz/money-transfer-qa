"""Starts the app and turns refused requests into responses."""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app import api, db, pages
from app.bank import BankError


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.set_up()
    yield
    db.pool.close()


app = FastAPI(title="Money Transfer", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
app.include_router(api.router)
app.include_router(pages.router)


@app.get("/health", include_in_schema=False)
def health() -> dict:
    return {"status": "ok"}


@app.exception_handler(BankError)
def refused(request: Request, error: BankError):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"code": error.code, "message": error.message}, error.status)
    if error.status == 401:
        return RedirectResponse("/login", status_code=303)
    return pages.templates.TemplateResponse(
        request, "error.html", {"message": error.message}, status_code=error.status
    )


@app.exception_handler(RequestValidationError)
def malformed(_: Request, error: RequestValidationError) -> JSONResponse:
    fields = ", ".join(str(e["loc"][-1]) for e in error.errors())
    return JSONResponse(
        {"code": "invalid_request", "message": f"Missing or wrong type: {fields}."}, 422
    )
