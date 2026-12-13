"""서버에서 발생한 오류를 하나의 JSON 규격으로 응답한다."""

import logging
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.exceptions import AppException

logger = logging.getLogger("app.error")

INTERNAL_ERROR_CODE = "INTERNAL_SERVER_ERROR"
INTERNAL_ERROR_MESSAGE = "서버 내부 오류가 발생했습니다. 잠시 후 다시 시도해 주세요."


def build_error_response(
    *,
    path: str,
    status_code: int,
    error_code: str,
    message: str,
    detail: Any = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """
    표준 오류 응답을 만든다.

    화면은 문구(message)가 아니라 error_code로 분기한다.
    detail은 기존 화면이 읽던 값을 그대로 유지하기 위한 호환 필드다.
    """
    return JSONResponse(
        status_code=status_code,
        content={
            "status": "error",
            "code": status_code,
            "error_code": error_code,
            "message": message,
            "detail": message if detail is None else detail,
            "path": path,
            "timestamp": datetime.now(UTC).isoformat(),
        },
        headers=headers,
    )


def _http_error_code(status_code: int) -> str:
    """HTTP 상태 코드를 NOT_FOUND 같은 이름으로 바꾼다."""
    try:
        return HTTPStatus(status_code).name
    except ValueError:
        return f"HTTP_{status_code}"


def _http_error_message(status_code: int, detail: Any) -> str:
    if isinstance(detail, str) and detail.strip():
        return detail

    if isinstance(detail, dict) and isinstance(detail.get("message"), str):
        return detail["message"]

    try:
        return HTTPStatus(status_code).phrase
    except ValueError:
        return "요청을 처리할 수 없습니다."


async def handle_app_exception(request: Request, exc: AppException) -> JSONResponse:
    return build_error_response(
        path=request.url.path,
        status_code=exc.status_code,
        error_code=exc.error_code,
        message=exc.detail,
        headers=exc.headers,
    )


async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return build_error_response(
        path=request.url.path,
        status_code=exc.status_code,
        error_code=_http_error_code(exc.status_code),
        message=_http_error_message(exc.status_code, exc.detail),
        detail=exc.detail,
        headers=dict(exc.headers) if exc.headers else None,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """비즈니스 예외와 HTTPException을 표준 오류 응답으로 바꾸는 핸들러를 등록한다."""
    app.add_exception_handler(AppException, handle_app_exception)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, handle_http_exception)  # type: ignore[arg-type]


class UnhandledExceptionMiddleware:
    """
    어디에서도 처리하지 못한 예외를 500 표준 오류 응답으로 바꾼다.

    FastAPI의 Exception 핸들러는 CORS 미들웨어 바깥에서 응답을 보내서
    브라우저가 응답 본문을 읽지 못한다. 그래서 CORS 안쪽에 두는 미들웨어로 만든다.
    내부 오류 내용은 로그에만 남기고 응답에는 넣지 않는다.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def send_and_track(message: Message) -> None:
            nonlocal response_started

            if message["type"] == "http.response.start":
                response_started = True

            await send(message)

        try:
            await self.app(scope, receive, send_and_track)
        except Exception:
            logger.exception("처리되지 않은 예외. %s %s", scope["method"], scope["path"])

            # 이미 응답을 보내기 시작했다면 형식을 바꿀 수 없다.
            if response_started:
                raise

            response = build_error_response(
                path=scope["path"],
                status_code=HTTPStatus.INTERNAL_SERVER_ERROR.value,
                error_code=INTERNAL_ERROR_CODE,
                message=INTERNAL_ERROR_MESSAGE,
            )
            await response(scope, receive, send)
