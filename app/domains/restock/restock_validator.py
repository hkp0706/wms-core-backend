"""Restock Agent 추천 수량을 결정론 규칙으로 검증·보정한다."""

from app.domains.restock.schemas.restock import (
    RestockRecommendationRequest,
    RestockRecommendationResponse,
)
from app.models.wms import RestockProposalSource


def calculate_order_quantity_bounds(
    request: RestockRecommendationRequest,
) -> tuple[int, int]:
    """
    입력값만으로 추천 발주 수량의 (하한, 상한)을 계산한다.

    - 상한: 한 주기 예상 수요 + 반려 대체 수량 + 안전재고 기준.
      현재 재고가 0이어도 이보다 많이 발주할 근거가 입력에 없다.
    - 하한: 안전재고 부족 건은 부족분만큼은 채워야 한다.
      반려 대체 건은 재고가 충분하면 발주가 필요 없으므로 0이다.
    """
    safety_stock_quantity = request.safety_stock_quantity or 0
    effective_stock = request.current_stock + request.pending_auto_po_quantity

    upper_bound = request.recent_sales_quantity + request.rejected_quantity + safety_stock_quantity

    if request.proposal_source == RestockProposalSource.SAFETY_STOCK:
        lower_bound = max(0, safety_stock_quantity - effective_stock)
    else:
        lower_bound = 0

    return lower_bound, upper_bound


def validate_restock_recommendation(
    request: RestockRecommendationRequest,
    recommendation: RestockRecommendationResponse,
) -> RestockRecommendationResponse:
    """
    LLM 추천 수량이 범위를 벗어나면 가장 가까운 경계값으로 보정한다.

    보정한 경우 관리자가 알 수 있도록 evidence에 보정 사실을 남긴다.
    """
    lower_bound, upper_bound = calculate_order_quantity_bounds(request)
    llm_quantity = recommendation.recommended_order_quantity
    validated_quantity = min(max(llm_quantity, lower_bound), upper_bound)

    if validated_quantity == llm_quantity:
        return recommendation

    return recommendation.model_copy(
        update={
            "recommended_order_quantity": validated_quantity,
            "evidence": [
                *recommendation.evidence,
                f"[Validator] LLM 추천 수량 {llm_quantity}권이 허용 범위"
                f"({lower_bound}~{upper_bound}권)를 벗어나 {validated_quantity}권으로 보정했습니다.",
            ],
        }
    )
    