from app.domains.restock.restock_validator import (
    calculate_order_quantity_bounds,
    validate_restock_recommendation,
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


def _build_recommendation(quantity: int) -> RestockRecommendationResponse:
    return RestockRecommendationResponse(
        isbn="9788900000001",
        book_title="테스트 도서",
        recommended_order_quantity=quantity,
        reason_summary="테스트 추천",
        evidence=["최근 판매량 10권"],
        risk_level="MEDIUM",
    )


def test_quantity_within_bounds_is_returned_unchanged():
    request = _build_request()
    recommendation = _build_recommendation(9)

    result = validate_restock_recommendation(request, recommendation)

    assert result is recommendation


def test_quantity_above_upper_bound_is_clamped_with_evidence():
    # 상한 = 최근 판매 10 + 반려 2 + 안전재고 0 = 12
    request = _build_request()
    recommendation = _build_recommendation(500)

    result = validate_restock_recommendation(request, recommendation)

    assert result.recommended_order_quantity == 12
    assert result.evidence[0] == "최근 판매량 10권"
    assert "[Validator]" in result.evidence[-1]
    # 원본 응답은 바꾸지 않는다.
    assert recommendation.recommended_order_quantity == 500


def test_safety_stock_quantity_below_shortage_is_raised_to_lower_bound():
    # 하한 = 안전재고 20 - (재고 3 + 입고 예정 5) = 12
    request = _build_request(
        proposal_source=RestockProposalSource.SAFETY_STOCK,
        pending_auto_po_quantity=5,
        rejected_quantity=0,
        rejection_reason_code="SAFETY_STOCK_SHORTAGE",
        safety_stock_quantity=20,
    )
    recommendation = _build_recommendation(0)

    result = validate_restock_recommendation(request, recommendation)

    assert calculate_order_quantity_bounds(request) == (12, 30)
    assert result.recommended_order_quantity == 12
    assert "[Validator]" in result.evidence[-1]


def test_return_rejection_allows_zero_quantity():
    request = _build_request(current_stock=100)
    recommendation = _build_recommendation(0)

    result = validate_restock_recommendation(request, recommendation)

    assert result is recommendation
    