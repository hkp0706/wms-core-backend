import logging

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

from app.core.request_logging import PROCESS_TIME_HEADER, RequestLoggingMiddleware


def _build_client() -> TestClient:
    app = FastAPI()
    app.add_middleware(RequestLoggingMiddleware)

    @app.get("/ok")
    def ok():
        return {"result": "ok"}

    @app.get("/boom")
    def boom():
        raise RuntimeError("테스트용 오류")

    @app.get("/stream")
    def stream():
        return StreamingResponse(iter(["a", "b", "c"]), media_type="text/plain")

    return TestClient(app, raise_server_exceptions=False)


def test_response_has_process_time_header():
    response = _build_client().get("/ok")

    assert response.status_code == 200
    assert float(response.headers[PROCESS_TIME_HEADER]) >= 0


def test_request_is_logged_with_method_path_and_status(caplog):
    with caplog.at_level(logging.INFO, logger="app.request"):
        _build_client().get("/ok")

    assert any("GET /ok -> 200" in record.getMessage() for record in caplog.records)


def test_not_found_is_logged_with_404(caplog):
    with caplog.at_level(logging.INFO, logger="app.request"):
        response = _build_client().get("/missing")

    assert response.status_code == 404
    assert any("GET /missing -> 404" in record.getMessage() for record in caplog.records)


def test_unhandled_error_is_logged_as_500(caplog):
    with caplog.at_level(logging.INFO, logger="app.request"):
        response = _build_client().get("/boom")

    assert response.status_code == 500
    assert any("GET /boom -> 500" in record.getMessage() for record in caplog.records)


def test_streaming_response_body_is_not_changed():
    response = _build_client().get("/stream")

    assert response.text == "abc"
    assert PROCESS_TIME_HEADER in response.headers
