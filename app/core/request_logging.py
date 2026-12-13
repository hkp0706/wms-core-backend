"""요청 경로·상태 코드·처리 시간(ms)을 기록하고 X-Process-Time 헤더로 돌려준다."""

import logging
import time

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("app.request")

PROCESS_TIME_HEADER = "X-Process-Time"


class RequestLoggingMiddleware:
    """
    모든 HTTP 요청의 처리 시간을 잰다.

    SSE처럼 응답이 길게 이어지는 엔드포인트가 있어서, 응답 본문을 모아 두는
    BaseHTTPMiddleware 대신 ASGI 메시지를 그대로 흘려보내는 방식으로 만든다.
    헤더에는 응답을 시작하기까지 걸린 시간이, 로그에는 응답이 끝나기까지 걸린 시간이 남는다.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started_at = time.perf_counter()
        # 응답을 시작하지 못하고 예외로 끝난 요청은 500으로 기록한다.
        status_code = 500

        async def send_with_process_time(message: Message) -> None:
            nonlocal status_code

            if message["type"] == "http.response.start":
                status_code = message["status"]
                elapsed_ms = (time.perf_counter() - started_at) * 1000
                MutableHeaders(scope=message).append(PROCESS_TIME_HEADER, f"{elapsed_ms:.1f}")

            await send(message)

        try:
            await self.app(scope, receive, send_with_process_time)
        finally:
            elapsed_ms = (time.perf_counter() - started_at) * 1000
            logger.info(
                "%s %s -> %s (%.1fms)",
                scope["method"],
                scope["path"],
                status_code,
                elapsed_ms,
            )
