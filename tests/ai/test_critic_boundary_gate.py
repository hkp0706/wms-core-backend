import pytest

from app.ai import agents, supervisor
from app.ai.agents import critic as agents_critic
from app.ai.agents.policy import (
    POLICY_VERSION,
    calculate_ubci_grade,
    calculate_ubci_score,
)

# 감점 15 + 15 + 10 = 40 -> 60점 (경계 구간 안)
BOUNDARY_DEFECTS = [
    {"type": "COVER_TEAR", "ratio": 20.0},
    {"type": "LIBRARY_STAMP", "ratio": 20.0},
    {"type": "COVER_SCRATCH", "ratio": 20.0},
]

# 감점 15 + 15 + 2 = 32 -> 68점 (경계 구간 밖)
OUTSIDE_DEFECTS = [
    {"type": "COVER_TEAR", "ratio": 20.0},
    {"type": "LIBRARY_STAMP", "ratio": 20.0},
    {"type": "STICKER_MARK", "ratio": 1.0},
]


def make_state(defects, **overrides):
    """Policy가 실제로 계산한 것과 같은 점수·감점 내역을 가진 상태를 만든다."""
    score, breakdown, fatal = calculate_ubci_score(defects)
    state = {
        "tenant_id": "DEV_TEST",
        "is_mint": False,
        "defects": defects,
        "vision_confidence": 0.93,
        "ubci_score": score,
        "predicted_grade": calculate_ubci_grade(score, fatal),
        "score_breakdown": breakdown,
        "fatal_defect_detected": fatal,
        "grade_reason_code": "COVER_TEAR",
        "rule_reference": POLICY_VERSION,
        "policy_confidence": 0.91,
        "revision_count": 0,
        "human_feedback": None,
        "final_report": None,
    }
    state.update(overrides)

    return state


def make_ok_rag_result():
    return {
        "reason_code": "OK",
        "repair_directive": None,
        "critic_rag_used": True,
        "critic_retrieved_case_ids": ["DEV-001"],
        "critic_retrieval_scores": [0.9],
        "critic_retrieval_count": 1,
        "critic_decision_source": "RULE_AND_RAG",
        "critic_explanation": "유사 판례와 일치합니다.",
        "critic_rag_confidence": 0.9,
        "critic_prompt_version": agents_critic.CRITIC_PROMPT_VERSION,
    }


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (57.9, False),
        (58, True),
        (62.5, True),
        (66, True),
        (66.1, False),
    ],
)
def test_boundary_range_includes_both_ends(score, expected):
    assert agents_critic.is_boundary_ambiguous_score(score) is expected


def test_boundary_score_goes_to_hitl_without_rag(monkeypatch):
    monkeypatch.setattr(
        agents_critic,
        "evaluate_with_precedents",
        lambda state: pytest.fail("경계 구간은 판례 RAG를 호출하면 안 됩니다."),
    )
    state = make_state(BOUNDARY_DEFECTS)
    assert state["ubci_score"] == 60.0

    result = agents.critic_agent(state)

    assert result["reason_code"] == "BOUNDARY_AMBIGUOUS_HITL"
    assert "58~66" in result["repair_directive"]
    assert result["critic_rag_used"] is False
    assert result["overall_confidence"] is None


def test_score_outside_boundary_runs_rag(monkeypatch):
    monkeypatch.setattr(
        agents_critic,
        "evaluate_with_precedents",
        lambda state: make_ok_rag_result(),
    )
    state = make_state(OUTSIDE_DEFECTS)
    assert state["ubci_score"] == 68.0

    result = agents.critic_agent(state)

    assert result["reason_code"] == "OK"
    assert result["critic_rag_used"] is True


def test_supervisor_routes_boundary_code_to_human():
    state = make_state(
        BOUNDARY_DEFECTS,
        reason_code="BOUNDARY_AMBIGUOUS_HITL",
        revision_count=1,
    )

    assert supervisor.route_from_supervisor(state) == "human_node"
