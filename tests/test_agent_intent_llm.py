import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.config import settings
from app.main import app


client = TestClient(app)


def _mock_llm_intent(label: str):
    msg = MagicMock()
    msg.content = label
    choice = MagicMock()
    choice.message = msg
    resp = MagicMock()
    resp.choices = [choice]
    return resp


def test_llm_intent_classifier_can_route_ambiguous_input_to_chat(monkeypatch):
    monkeypatch.setattr(settings, "LLM_API_KEY", "sk-test-nonempty")

    with patch(
        "app.services.agent_orchestrator_service.llm_service.chat_completion",
        new_callable=AsyncMock,
        return_value=_mock_llm_intent("chat"),
    ), patch(
        "app.services.agent_orchestrator_service.dual_retriever_service.retrieve",
        side_effect=AssertionError("chat 意图不应触发证据检索"),
    ):
        r = client.post("/api/v1/agent/query", json={"question": "能讲讲吗"})
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "completed"
        assert body["answer"]["intent_type"] == "chat"
        assert body["evidence"] == []

