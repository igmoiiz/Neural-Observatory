"""Consistent error responses: ``{"error": {code, message, details, request_id}}``."""

import logging
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

log = logging.getLogger("observatory_api")

REQUEST_ID_HEADER = "X-Request-ID"


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details


def not_found(kind: str, identifier: str) -> ApiError:
    return ApiError(404, f"{kind}_not_found", f"{kind} {identifier!r} does not exist")


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", None) or uuid4().hex


def error_response(request: Request, status: int, code: str, message: str, details: Any = None):
    request_id = _request_id(request)
    body = {
        "error": {"code": code, "message": message, "details": details, "request_id": request_id}
    }
    return JSONResponse(body, status_code=status, headers={REQUEST_ID_HEADER: request_id})


class RequestIdMiddleware:
    """Assigns a request ID and returns it in the ``X-Request-ID`` header."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [
                    (k, v)
                    for k, v in message.get("headers", [])
                    if k.lower() != REQUEST_ID_HEADER.lower().encode()
                ]
                headers.append((REQUEST_ID_HEADER.lower().encode(), request_id.encode()))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_id)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError):
        return error_response(request, exc.status, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        # Echo locations and messages only, never the submitted input.
        details = [
            {"loc": list(err.get("loc", ())), "msg": err.get("msg"), "type": err.get("type")}
            for err in exc.errors()
        ]
        return error_response(request, 422, "validation_error", "Request is invalid", details)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        code = "not_found" if exc.status_code == 404 else f"http_{exc.status_code}"
        return error_response(request, exc.status_code, code, str(exc.detail))

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        log.exception("unhandled error (request_id=%s)", _request_id(request))
        return error_response(request, 500, "internal_error", "Internal server error")


SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class OriginGuardMiddleware:
    """Blocks cross-site state-changing requests to the loopback API (Security.md §13).

    A web page can make the user's browser POST to 127.0.0.1; the Host allowlist does
    not stop that and unguessable IDs are not authorization. Non-safe requests must
    carry no Origin (non-browser clients) or an allowlisted one, and any body must be
    ``application/json`` (blocks CORS-simple ``text/plain`` form posts).
    """

    def __init__(self, app: ASGIApp, allowed_origins: tuple[str, ...]) -> None:
        self.app = app
        self.allowed = frozenset(allowed_origins)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in SAFE_METHODS:
            headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
            origin = headers.get("origin")
            content_type = headers.get("content-type", "").split(";", 1)[0].strip().lower()
            has_body = headers.get("content-length", "0") not in ("", "0") or (
                "transfer-encoding" in headers
            )
            problem = None
            if origin is not None and origin not in self.allowed:
                problem = ("origin_not_allowed", "cross-origin request refused")
            elif has_body and content_type != "application/json":
                problem = ("unsupported_media_type", "request bodies must be application/json")
            if problem is not None:
                request = Request(scope)
                status = 403 if problem[0] == "origin_not_allowed" else 415
                response = error_response(request, status, *problem)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
