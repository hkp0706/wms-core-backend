from datetime import datetime

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

from app.core.error_handlers import (
    INTERNAL_ERROR_CODE,
    UnhandledExceptionMiddleware,
    register_exception_handlers,
)
from app.core.exceptions import AppException

ORIGIN = "http://localhost:3000"


def _build_client() -> TestClient:
    app = FastAPI()
    register_exception_handlers(app)
    app.add_middleware(UnhandledExceptionMiddleware)
    app.add_middleware(CORSMiddleware, allow_origins=[ORIGIN])

    @app.get("/app-error")
    def app_error():
        raise AppException(
            status_code=409,
            detail="이미 처리된 요청입니다.",
            error_code="ALREADY_PROCESSED",
            headers={"X-Test": "1"},
        )

    @app.get("/http-error")
    def http_error():
        raise HTTPException(status_code=404, detail="도서를 찾을 수 없습니다.")

    @app.get("/http-error-dict")
    def http_error_dict():
        raise HTTPException(
            status_code=400,
            detail={"message": "파일 형식이 올바르지 않습니다.", "errors": ["2행 오류"]},
        )

    @app.get("/boom")
    def boom():
        raise RuntimeError("DB 비밀번호가 포함된 내부 오류")

    return TestClient(app)


def test_app_exception_uses_standard_format():
    response = _build_client().get("/app-error")
    body = response.json()

    assert response.status_code == 409
    assert response.headers["X-Test"] == "1"
    assert body["status"] == "error"
    assert body["code"] == 409
    assert body["error_code"] == "ALREADY_PROCESSED"
    assert body["message"] == "이미 처리된 요청입니다."
    assert body["path"] == "/app-error"
    assert datetime.fromisoformat(body["timestamp"]).tzinfo is not None
    # 기존 화면이 읽는 detail은 그대로 유지한다.
    assert body["detail"] == "이미 처리된 요청입니다."


def test_http_exception_gets_error_code_from_status():
    body = _build_client().get("/http-error").json()

    assert body["code"] == 404
    assert body["error_code"] == "NOT_FOUND"
    assert body["message"] == "도서를 찾을 수 없습니다."
    assert body["detail"] == "도서를 찾을 수 없습니다."


def test_http_exception_keeps_dict_detail():
    body = _build_client().get("/http-error-dict").json()

    assert body["error_code"] == "BAD_REQUEST"
    assert body["message"] == "파일 형식이 올바르지 않습니다."
    assert body["detail"] == {
        "message": "파일 형식이 올바르지 않습니다.",
        "errors": ["2행 오류"],
    }


def test_unknown_route_uses_standard_format():
    body = _build_client().get("/missing").json()

    assert body["error_code"] == "NOT_FOUND"
    assert body["path"] == "/missing"


def test_unexpected_error_returns_500_without_internal_message():
    response = _build_client().get("/boom", headers={"Origin": ORIGIN})
    body = response.json()

    assert response.status_code == 500
    assert body["error_code"] == INTERNAL_ERROR_CODE
    assert "비밀번호" not in response.text
    # 브라우저가 500 응답 본문을 읽을 수 있도록 CORS 헤더가 붙어야 한다.
    assert response.headers["access-control-allow-origin"] == ORIGIN
