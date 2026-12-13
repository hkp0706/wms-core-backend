from app.domains.restock import restock_service
from app.domains.restock.restock_validator import (
    FALLBACK_RULE_TAG,
    build_fallback_recommendation,
)
from app.domains.restock.schemas.restock import (
    RestockRecommendationRequest,
    RestockRecommendationResponse,
)
from app.models.wms import RestockProposalSource


def _build_request(**overrides) -> RestockRecommendationRequest:
    values = {
        "isbn": "9788900000001",
        "book_title": "테스트 도서",
        "recent_sales_quantity": 10,
        "current_stock": 3,
        "pending_auto_po_quantity": 0,
        "rejected_quantity": 2,
        "rejection_reason_code": "COVER_TEAR",
    }
    values.update(overrides)

    return RestockRecommendationRequest(**values)


def test_fallback_for_return_rejection_uses_demand_plus_rejected_minus_stock():
    # 최근 판매 10 + 반려 2 - 실질 가용 3 = 9
    result = build_fallback_recommendation(_build_request())

    assert result.recommended_order_quantity == 9
    assert result.reason_summary.startswith(FALLBACK_RULE_TAG)
    # 실질 가용 3권 < 예상 수요 10권
    assert result.risk_level == "HIGH"


def test_fallback_for_safety_stock_fills_shortage():
    # 안전재고 20 - (재고 12 + 입고 예정 3) = 5
    request = _build_request(
        proposal_source=RestockProposalSource.SAFETY_STOCK,
        current_stock=12,
        pending_auto_po_quantity=3,
        rejected_quantity=0,
        rejection_reason_code="SAFETY_STOCK_SHORTAGE",
        safety_stock_quantity=20,
    )

    result = build_fallback_recommendation(request)

    assert result.recommended_order_quantity == 5
    # 실질 가용 15권 >= 예상 수요 10권
    assert result.risk_level == "MEDIUM"


def test_fallback_returns_zero_when_stock_is_sufficient():
    result = build_fallback_recommendation(_build_request(current_stock=100))

    assert result.recommended_order_quantity == 0
    assert result.risk_level == "LOW"


def test_generate_falls_back_when_agent_raises(monkeypatch):
    def failing_agent(request):
        raise RuntimeError("OpenAI 호출 실패")

    monkeypatch.setattr(restock_service, "restock_agent", failing_agent)

    result = restock_service.generate_restock_recommendation(_build_request())

    assert result.recommended_order_quantity == 9
    assert result.reason_summary.startswith(FALLBACK_RULE_TAG)


def test_generate_validates_agent_result_on_success(monkeypatch):
    def over_ordering_agent(request):
        return RestockRecommendationResponse(
            isbn=request.isbn,
            book_title=request.book_title,
            recommended_order_quantity=500,
            reason_summary="테스트 추천",
            evidence=[],
            risk_level="HIGH",
        )

    monkeypatch.setattr(restock_service, "restock_agent", over_ordering_agent)

    result = restock_service.generate_restock_recommendation(_build_request())

    # 상한 = 최근 판매 10 + 반려 2 = 12
    assert result.recommended_order_quantity == 12
    assert not result.reason_summary.startswith(FALLBACK_RULE_TAG)
