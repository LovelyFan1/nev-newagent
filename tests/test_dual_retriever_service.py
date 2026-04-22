import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.dual_retriever_service import DualRetrieverService


def test_dual_retriever_returns_local_and_web_evidence():
    service = DualRetrieverService()

    def fake_web(*args, **kwargs):
        return [
            {
                "title": "新能源行业价格战持续",
                "url": "https://example.com/news-1",
                "published_at": "2026-04-01",
                "excerpt": "头部车企在核心市场继续降价。",
                "confidence": 0.72,
            }
        ]

    service._fetch_web_news = fake_web
    evidence = service.retrieve(question="请分析比亚迪近1年风险", time_range="近1年")

    source_types = {item["source_type"] for item in evidence}
    assert "local_indicator" in source_types
    assert "web" in source_types
    assert all("source" in item for item in evidence)
    assert all("title" in item for item in evidence)
    assert all("url_or_path" in item for item in evidence)
    assert all(0.0 <= item["confidence"] <= 1.0 for item in evidence)


def test_dual_retriever_adds_web_explanation_when_web_unavailable():
    service = DualRetrieverService()

    def fake_web(*args, **kwargs):
        return []

    service._fetch_web_news = fake_web
    evidence = service.retrieve(question="请分析理想近1年风险", time_range="近1年")

    web_items = [item for item in evidence if item["source_type"] == "web"]
    assert len(web_items) >= 1
    assert "未检索到可用联网公开信息" in web_items[0]["excerpt"]
