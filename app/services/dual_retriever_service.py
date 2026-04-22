"""
双检索服务：本地指标 + 联网公开信息，并统一为证据对象。
"""
import re
from urllib.parse import quote_plus
from datetime import datetime, timezone
from typing import Dict, List, Optional
from xml.etree import ElementTree

import requests

from app.services.akshare_evidence_service import collect_evidence
from app.services.cleaned_db_evidence_service import cleaned_db_evidence_service
from app.services.indicator_service import indicator_service
from app.services.seed_evidence_service import maybe_append_stub


class DualRetrieverService:
    def __init__(self):
        self._enterprise_alias = {
            # A股
            "比亚迪": "002594",
            "长城汽车": "601633",
            "广汽集团": "601238",
            "上汽集团": "600104",
            "长安汽车": "000625",
            "吉利汽车": "601127",
            # 港股
            "理想汽车": "02015",
            "理想": "02015",
            "小鹏汽车": "09868",
            "小鹏": "09868",
            "蔚来": "09866",
            "吉利": "00175",
            "吉利汽车": "00175",
            # 美股
            "特斯拉": "TSLA",
        }
        # 联网检索采用"权威来源 + 主流可信来源"的平衡策略。
        self._authoritative_feeds = [
            {
                "name": "上海证券交易所",
                "url": "https://www.sse.com.cn/rss/sse_news.xml",
                "confidence": 0.83,
            },
            {
                "name": "深圳证券交易所",
                "url": "https://www.szse.cn/rss/index.xml",
                "confidence": 0.78,
            },
            {
                "name": "中国政府网",
                "url": "https://www.gov.cn/rss/govnews.xml",
                "confidence": 0.8,
            },
        ]
        self._search_feeds = [
            {
                "name": "Bing News 中文",
                "url_template": "https://www.bing.com/news/search?q={query}&format=rss&setlang=zh-cn",
                "confidence": 0.7,
            },
            {
                "name": "Bing News 国际财经",
                "url_template": "https://www.bing.com/news/search?q={query}%20finance&format=rss&setlang=en-us",
                "confidence": 0.68,
            },
        ]

    def _infer_stock_code(self, question: str) -> Optional[str]:
        code_match = re.search(r"\b\d{6}\b", question or "")
        if code_match:
            return code_match.group(0)

        for alias, code in self._enterprise_alias.items():
            if alias in (question or ""):
                return code
        return None

    def _avoid_unrelated_a_share_samples(self, question: str) -> bool:
        """
        用户只问港股/美股常见车企（本地无 JSON 指标）时，禁止用仓库里其它 A 股样例充当「同行业」，
        否则会出现「用比亚迪/长城代替小鹏」的误导。
        """
        q = question or ""
        if re.search(r"\b[036]\d{5}\b", q):
            return False
        if any(x in q for x in ("比亚迪", "长城汽车", "广汽", "上汽", "002594", "601633", "601238", "600104")):
            return False
        markers = (
            "小鹏汽车",
            "小鹏",
            "蔚来",
            "特斯拉",
            "理想汽车",
            "理想",
        )
        return any(m in q for m in markers)

    def _build_local_evidence(self, question: str, time_range: Optional[str], max_items: int = 2) -> List[Dict]:
        evidence: List[Dict] = []
        stock_code = self._infer_stock_code(question)
        candidates = []

        # 港股/美股代码不走本地 JSON 指标（目录仅为 A 股样例）；AkShare 在 retrieve 中另行补齐
        if stock_code and stock_code.isdigit() and len(stock_code) == 6:
            one = indicator_service.get_enterprise_indicators(stock_code)
            if one:
                candidates = [one]
        if not candidates and not self._avoid_unrelated_a_share_samples(question):
            candidates = indicator_service.get_all_indicators()[:max_items]

        for idx, item in enumerate(candidates[:max_items], start=1):
            enterprise_name = item.get("enterprise_name", "未知企业")
            report_date = item.get("report_date")
            path_hint = f"local://indicators/{item.get('stock_code', 'unknown')}_{report_date}.json"
            overall = item.get("overall", {})
            excerpt = (
                f"{enterprise_name} 综合评分 {overall.get('total_score', 'N/A')}，"
                f"风险等级 {overall.get('risk_level_color', 'N/A')}，"
                f"关注项: {', '.join(overall.get('key_warnings', [])[:2]) or '无'}。"
            )
            evidence.append(
                {
                    "evidence_id": f"ev_local_{idx:03d}",
                    "source_type": "local_indicator",
                    "source": "indicator_service",
                    "title": f"{enterprise_name} 指标摘要",
                    "url_or_path": path_hint,
                    "published_at": report_date,
                    "excerpt": excerpt,
                    "confidence": 0.88,
                    "evidence_type": "fact",
                }
            )
        return evidence

    def _strip_html(self, text: str) -> str:
        if not text:
            return ""
        return re.sub(r"<[^>]+>", "", text).strip()

    def _parse_feed_items(self, feed_text: str, source_name: str, source_url: str, confidence: float, max_items: int) -> List[Dict]:
        root = ElementTree.fromstring(feed_text)
        items: List[Dict] = []

        # RSS: channel/item
        rss_items = root.findall("./channel/item")
        if rss_items:
            for node in rss_items[:max_items]:
                title = (node.findtext("title") or "").strip()
                link = (node.findtext("link") or "").strip()
                pub_date = (node.findtext("pubDate") or "").strip()
                desc = self._strip_html((node.findtext("description") or "").strip())
                items.append(
                    {
                        "title": title or f"{source_name}公开信息",
                        "url": link or source_url,
                        "published_at": pub_date or datetime.now(timezone.utc).date().isoformat(),
                        "excerpt": desc[:160] if desc else f"来自{source_name}的公开信息。",
                        "confidence": confidence,
                        "source": source_name,
                    }
                )
            return items

        # Atom: entry
        atom_items = root.findall(".//{http://www.w3.org/2005/Atom}entry")
        for node in atom_items[:max_items]:
            title = (node.findtext("{http://www.w3.org/2005/Atom}title") or "").strip()
            updated = (node.findtext("{http://www.w3.org/2005/Atom}updated") or "").strip()
            summary = self._strip_html((node.findtext("{http://www.w3.org/2005/Atom}summary") or "").strip())
            link_node = node.find("{http://www.w3.org/2005/Atom}link")
            link = link_node.get("href") if link_node is not None else source_url
            items.append(
                {
                    "title": title or f"{source_name}公开信息",
                    "url": link or source_url,
                    "published_at": updated or datetime.now(timezone.utc).date().isoformat(),
                    "excerpt": summary[:160] if summary else f"来自{source_name}的公开信息。",
                    "confidence": confidence,
                    "source": source_name,
                }
            )
        return items

    def _enrich_news_query(self, question: str) -> str:
        """为 Bing 等补充关键词，提高车企/港股相关命中率。"""
        q = (question or "").strip() or "新能源汽车 车企 风险 经营"
        hints: List[str] = []
        if "小鹏" in q:
            hints.append("小鹏汽车 XPEV 港股 09868")
        if "蔚来" in q:
            hints.append("蔚来汽车 NIO")
        if "理想" in q:
            hints.append("理想汽车 港股")
        if "比亚迪" in q:
            hints.append("比亚迪 002594")
        if hints:
            return f"{q} {' '.join(hints)}"
        return q

    def _fetch_web_news(self, question: str, max_items: int = 2) -> List[Dict]:
        base_q = self._enrich_news_query(question)
        query = quote_plus(base_q)
        authoritative_items: List[Dict] = []
        for feed in self._authoritative_feeds:
            if len(authoritative_items) >= max_items:
                break
            try:
                resp = requests.get(feed["url"], timeout=8, headers={"User-Agent": "Mozilla/5.0"})
                resp.raise_for_status()
                parsed = self._parse_feed_items(
                    feed_text=resp.text,
                    source_name=feed["name"],
                    source_url=feed["url"],
                    confidence=feed["confidence"],
                    max_items=max_items - len(authoritative_items),
                )
                authoritative_items.extend(parsed)
            except Exception:
                continue

        # 若权威源覆盖不足，补充主流可信新闻检索来源，增强泛化问题可回答性。
        mixed_items: List[Dict] = list(authoritative_items)
        for feed in self._search_feeds:
            if len(mixed_items) >= max_items:
                break
            try:
                search_url = feed["url_template"].format(query=query)
                resp = requests.get(search_url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
                resp.raise_for_status()
                parsed = self._parse_feed_items(
                    feed_text=resp.text,
                    source_name=feed["name"],
                    source_url=search_url,
                    confidence=feed["confidence"],
                    max_items=max_items - len(mixed_items),
                )
                mixed_items.extend(parsed)
            except Exception:
                continue
        # 首轮无结果时，用短关键词再试一次（不依赖用户原文是否含「汽车」）
        if not mixed_items and any(k in (question or "") for k in ("小鹏", "蔚来", "理想")):
            alt = quote_plus("新能源汽车 销量 财报 港股")
            for feed in self._search_feeds:
                if len(mixed_items) >= max_items:
                    break
                try:
                    search_url = feed["url_template"].format(query=alt)
                    resp = requests.get(search_url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
                    resp.raise_for_status()
                    parsed = self._parse_feed_items(
                        feed_text=resp.text,
                        source_name=feed["name"],
                        source_url=search_url,
                        confidence=feed["confidence"] * 0.95,
                        max_items=max_items - len(mixed_items),
                    )
                    mixed_items.extend(parsed)
                except Exception:
                    continue
        return mixed_items[:max_items]

    def _build_web_evidence(self, question: str, max_items: int = 2) -> List[Dict]:
        evidence: List[Dict] = []
        try:
            news_items = self._fetch_web_news(question=question, max_items=max_items)
        except Exception:
            news_items = []

        if not news_items:
            return [
                {
                    "evidence_id": "ev_web_001",
                    "source_type": "web",
                    "source": "trusted_public_feeds",
                    "title": "公开信息检索结果",
                    "url_or_path": None,
                    "published_at": datetime.now(timezone.utc).date().isoformat(),
                    "excerpt": "未检索到可用联网公开信息，当前回答主要基于本地指标数据。",
                    "confidence": 0.35,
                    "evidence_type": "inference",
                }
            ]

        for idx, item in enumerate(news_items[:max_items], start=1):
            evidence.append(
                {
                    "evidence_id": f"ev_web_{idx:03d}",
                    "source_type": "web",
                    "source": item.get("source", "trusted_public_feeds"),
                    "title": item["title"],
                    "url_or_path": item["url"],
                    "published_at": item["published_at"],
                    "excerpt": item["excerpt"],
                    "confidence": item["confidence"],
                    "evidence_type": "fact",
                }
            )
        return evidence

    @staticmethod
    def _is_no_web_rss_hit(ev: Dict) -> bool:
        return ev.get("evidence_id") == "ev_web_001" and "未检索到可用联网公开信息" in (ev.get("excerpt") or "")

    def retrieve(self, question: str, time_range: Optional[str] = None) -> List[Dict]:
        db_cleaned = cleaned_db_evidence_service.collect(question=question, time_range=time_range)
        local_evidence = self._build_local_evidence(question=question, time_range=time_range)
        ak_items: List[Dict] = []
        try:
            ak_items = collect_evidence(question=question, time_range=time_range)
        except Exception:
            ak_items = []
        seed_items = maybe_append_stub(question=question, ak_evidence=ak_items)
        ak_items = seed_items + ak_items
        web_evidence = self._build_web_evidence(question=question)
        if ak_items:
            web_evidence = [w for w in web_evidence if not self._is_no_web_rss_hit(w)]
        return db_cleaned + local_evidence + ak_items + web_evidence


dual_retriever_service = DualRetrieverService()
