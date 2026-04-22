import os
import sys

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.main import app


client = TestClient(app)


def test_agent_query_contract_returns_clarification_when_needed():
    response = client.post(
        "/api/v1/agent/query",
        json={"question": "帮我做风险分析"},
    )
    assert response.status_code == 200
    payload = response.json()

    assert payload["status"] == "needs_clarification"
    assert payload["clarification"]["required"] is True
    assert isinstance(payload["clarification"]["questions"], list)
    assert payload["confidence"]["score"] <= 1.0
    assert payload["confidence"]["score"] >= 0.0
    assert "缺少" in payload["answer"]["summary"]
    assert any(q["question_id"] == "q_enterprise" for q in payload["clarification"]["questions"])
    assert any(q["question_id"] == "q_time_range" for q in payload["clarification"]["questions"])
    assert "企业" in payload["answer"]["user_facing_reply"]


def test_agent_query_contract_returns_evidence_when_ready():
    response = client.post(
        "/api/v1/agent/query",
        json={
            "question": "请对比比亚迪和理想近1年的风险机会",
            "time_range": "近1年",
            "output_mode": "answer",
        },
    )
    assert response.status_code == 200
    payload = response.json()

    assert payload["status"] == "completed"
    assert payload["answer"]["intent_type"] == "analysis"
    assert payload["clarification"]["required"] is False
    assert len(payload["evidence"]) >= 2
    assert all("source_type" in item for item in payload["evidence"])
    assert all("confidence" in item for item in payload["evidence"])
    assert payload["confidence"]["score"] > 0.0
    assert "traceable_conclusions" in payload["answer"]
    assert isinstance(payload["answer"]["user_facing_reply"], str)
    assert payload["answer"]["user_facing_reply"].strip() != ""
    assert len(payload["answer"]["traceable_conclusions"]) >= 1
    assert all(
        len(item.get("evidence_refs", [])) >= 1
        for item in payload["answer"]["traceable_conclusions"]
    )


def test_agent_query_chat_intent_returns_natural_reply_without_evidence():
    response = client.post(
        "/api/v1/agent/query",
        json={"question": "你好呀"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["answer"]["intent_type"] == "chat"
    assert payload["answer"]["user_facing_reply"]
    assert payload["evidence"] == []


def test_agent_query_chat_intent_for_laughter():
    response = client.post(
        "/api/v1/agent/query",
        json={"question": "哈哈哈"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["answer"]["intent_type"] == "chat"
    assert payload["evidence"] == []


def test_agent_query_gibberish_should_be_chat_not_analysis():
    response = client.post(
        "/api/v1/agent/query",
        json={"question": "无额欧去哦饿哦"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["answer"]["intent_type"] == "chat"
    assert payload["evidence"] == []


def test_agent_query_without_enterprise_should_require_clarification():
    response = client.post(
        "/api/v1/agent/query",
        json={"question": "给我看看这个怎么样"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "needs_clarification"
    assert payload["clarification"]["required"] is True
    assert any(q["question_id"] == "q_enterprise" for q in payload["clarification"]["questions"])
    assert payload["answer"]["risk_level"] == "unknown"


def test_agent_query_decision_intent_must_return_final_decision():
    response = client.post(
        "/api/v1/agent/query",
        json={
            "question": "小鹏汽车值得投资吗",
            "time_range": "近1年",
            "output_mode": "answer",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["answer"]["intent_type"] == "decision"
    assert payload["answer"]["final_decision"] in {"值得", "谨慎观望", "暂不建议"}
    assert payload["answer"]["decision_confidence"] in {"high", "medium", "low"}
    assert len(payload["answer"]["decision_conditions"]) >= 1


def test_agent_report_contract_returns_download_hint_and_traceable_evidence():
    response = client.post(
        "/api/v1/agent/report",
        json={
            "question": "请给出比亚迪近1年的风控与投资建议报告",
            "time_range": "近1年",
            "report_template": "investor",
        },
    )
    assert response.status_code == 200
    payload = response.json()

    assert payload["status"] == "completed"
    assert payload["report"] is not None
    assert payload["report"]["format"] == "markdown"
    assert payload["report"]["download_url"].startswith("/api/v1/agent/report/download/")
    assert len(payload["evidence"]) >= 2
    assert "## 可追溯结论" in payload["report"]["content"]
    assert "## 证据索引" in payload["report"]["content"]
    assert "[ev_" in payload["report"]["content"]


def test_agent_sources_returns_latest_session_evidence():
    query_resp = client.post(
        "/api/v1/agent/query",
        json={
            "question": "请对比比亚迪和理想近1年的风险机会",
            "time_range": "近1年",
            "output_mode": "answer",
        },
    )
    assert query_resp.status_code == 200
    query_payload = query_resp.json()
    session_id = query_payload["session_id"]

    source_resp = client.get(f"/api/v1/agent/sources/{session_id}")
    assert source_resp.status_code == 200
    source_payload = source_resp.json()

    assert source_payload["session_id"] == session_id
    assert source_payload["count"] >= 2
    assert isinstance(source_payload["sources"], list)


def test_agent_query_generates_question_specific_answer_text():
    first = client.post(
        "/api/v1/agent/query",
        json={
            "question": "请对比比亚迪和理想近1年的风险机会",
            "time_range": "近1年",
            "output_mode": "answer",
        },
    )
    second = client.post(
        "/api/v1/agent/query",
        json={
            "question": "请对比蔚来和小鹏近1年的风险机会",
            "time_range": "近1年",
            "output_mode": "answer",
        },
    )

    assert first.status_code == 200
    assert second.status_code == 200

    first_payload = first.json()
    second_payload = second.json()
    assert first_payload["status"] == "completed"
    assert second_payload["status"] == "completed"

    # 不同问题应生成不同回答文本，避免“所有问题都是同一回复”
    assert first_payload["answer"]["summary"] != second_payload["answer"]["summary"]
