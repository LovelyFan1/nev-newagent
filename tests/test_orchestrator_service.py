import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.orchestrator_service import OrchestratorService


def test_build_agent_plan_risk_alert_by_question():
    service = OrchestratorService()
    plan = service.build_agent_plan(question="请给我做这家车企的违约风险预警")

    assert plan["task_type"] == "risk_alert"
    assert plan["selected_agents"] == ["risk", "credit"]
    assert plan["strategy"] == "question_driven"


def test_build_agent_plan_supports_manual_override():
    service = OrchestratorService()
    plan = service.build_agent_plan(
        question="任意问题",
        selected_agents=["industry", "credit", "invalid_agent"],
    )

    assert plan["task_type"] == "custom"
    assert plan["selected_agents"] == ["industry", "credit"]
    assert plan["strategy"] == "manual_override"


def test_build_agent_plan_prefers_comparison_when_keywords_overlap():
    service = OrchestratorService()
    plan = service.build_agent_plan(question="请对比行业里两家车企的风险")

    assert plan["task_type"] == "comparison"
    assert plan["selected_agents"] == ["industry", "risk", "investment"]
