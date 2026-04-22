"""
从 MySQL 表 nev_cleaned_metric（清洗后 CSV 导入）生成 Agent 可追溯证据。
若 MySQL 不可用或表为空，则回退读取 data/nev_cleaned_cache.json（由 import 脚本生成）。
"""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from app.db.models import NevCleanedMetric
from app.db.session import SessionLocal

logger = logging.getLogger(__name__)

MANUAL_ALIASES: Dict[str, str] = {
    "比亚迪": "比亚迪股份有限公司",
    "蔚来": "蔚来汽车",
    "小鹏": "小鹏汽车",
    "理想": "理想汽车",
    "长城": "长城汽车",
    "吉利": "吉利汽车",
    "特斯拉": "特斯拉中国",
    "长安": "重庆长安汽车股份有限公司",
    "赛力斯": "赛力斯汽车",
    "埃安": "广汽埃安",
    "广汽埃安": "广汽埃安",
    "五菱": "上汽通用五菱",
    "零跑": "零跑汽车",
    "极氪": "极氪汽车",
}

_FIN_METRICS = ("营业收入", "净利润", "研发费用", "经营活动现金流")
_SALES_METRICS = ("年度销量", "新能源汽车年度销量", "单车营收")
_LEGAL_METRICS = ("被执行案件数量", "失信被执行次数", "股权质押比例")


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent.parent


def _cache_json_path() -> Path:
    env = os.getenv("NEV_CLEANED_CACHE_JSON")
    if env:
        return Path(env)
    return _project_root() / "data" / "nev_cleaned_cache.json"


def _parse_years(time_range: Optional[str]) -> List[int]:
    t = (time_range or "").strip()
    if any(x in t for x in ("近3年", "近三年", "3年", "三年")):
        return [2022, 2023, 2024]
    if any(x in t for x in ("近1年", "近一年", "1年", "一年", "最近一年")):
        return [2024]
    return [2024]


def _distinct_pairs_from_tuples(pairs: Sequence[Tuple[str, str]]) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    seen = set()
    for name, code in pairs:
        key = (name, code)
        if key not in seen:
            seen.add(key)
            out.append((name, code or ""))
    return out


def _distinct_pairs(session) -> List[Tuple[str, str]]:
    rows = (
        session.query(NevCleanedMetric.company_name, NevCleanedMetric.stock_code)
        .distinct()
        .all()
    )
    return _distinct_pairs_from_tuples(rows)


def _pairs_from_dict_rows(rows: List[dict]) -> List[Tuple[str, str]]:
    raw = [(str(r.get("company_name") or ""), str(r.get("stock_code") or "")) for r in rows]
    return _distinct_pairs_from_tuples(raw)


def _resolve_company(question: str, pairs: Sequence[Tuple[str, str]]) -> Optional[Tuple[str, str]]:
    q = (question or "").strip()
    if not q:
        return None

    for m in re.finditer(r"(?<!\d)(\d{6})(?!\d)", q):
        code = m.group(1)
        if code[0] in "036":
            for name, sc in pairs:
                if not sc or sc == "NA":
                    continue
                if str(sc).zfill(6) == code:
                    return (name, sc)

    for m in re.finditer(r"(?<!\d)(0\d{4})(?!\d)", q):
        code = m.group(1)
        for name, sc in pairs:
            if not sc or sc == "NA":
                continue
            if str(sc).zfill(5) == code.zfill(5):
                return (name, sc)

    um = re.search(r"\b(TSLA|XPEV|NIO|LI)\b", q, flags=re.IGNORECASE)
    if um:
        token = um.group(1).upper()
        for name, sc in pairs:
            if str(sc).upper() == token:
                return (name, sc)

    for alias, canonical in sorted(MANUAL_ALIASES.items(), key=lambda x: len(x[0]), reverse=True):
        if alias in q:
            for name, sc in pairs:
                if name == canonical:
                    return (name, sc)

    for name, sc in sorted(pairs, key=lambda x: len(x[0]), reverse=True):
        if name and name in q:
            return (name, sc)

    return None


def _fmt_metric_obj(
    m: Union[NevCleanedMetric, Dict[str, Any]],
) -> str:
    if isinstance(m, dict):
        v = str(m.get("value_raw") or "").strip()
        u = str(m.get("unit") or "").strip()
        mn = str(m.get("metric_name") or "").strip()
        return f"{mn}={v}{u}"
    v = (m.value_raw or "").strip()
    u = (m.unit or "").strip()
    return f"{m.metric_name}={v}{u}"


def _summarize_block_orm(
    rows: List[NevCleanedMetric],
    data_type: str,
    metric_names: Sequence[str],
    years: Sequence[int],
) -> str:
    parts: List[str] = []
    for y in years:
        for mn in metric_names:
            hit = next(
                (
                    r
                    for r in rows
                    if r.report_year == y
                    and r.data_type == data_type
                    and r.metric_name == mn
                ),
                None,
            )
            if hit:
                parts.append(f"{y}年 {_fmt_metric_obj(hit)}")
    return "；".join(parts[:24]) if parts else ""


def _summarize_block_dict(
    rows: List[dict],
    data_type: str,
    metric_names: Sequence[str],
    years: Sequence[int],
) -> str:
    parts: List[str] = []
    for y in years:
        for mn in metric_names:
            hit = next(
                (
                    r
                    for r in rows
                    if int(r.get("report_year") or 0) == y
                    and str(r.get("data_type") or "") == data_type
                    and str(r.get("metric_name") or "") == mn
                ),
                None,
            )
            if hit:
                parts.append(f"{y}年 {_fmt_metric_obj(hit)}")
    return "；".join(parts[:24]) if parts else ""


def _build_evidence_payload(
    company_name: str,
    stock_code: str,
    fin_excerpt: str,
    sales_excerpt: str,
    legal_excerpt: str,
    source_hint: str,
) -> List[Dict[str, Any]]:
    today = datetime.now(timezone.utc).date().isoformat()
    evidence: List[Dict[str, Any]] = []
    n = 1
    base_url = source_hint

    if fin_excerpt:
        evidence.append(
            {
                "evidence_id": f"ev_db_{n:03d}",
                "source_type": "db_cleaned",
                "source": "nev_cleaned_metric",
                "title": f"{company_name} 财务指标摘录（清洗库）",
                "url_or_path": base_url,
                "published_at": today,
                "excerpt": fin_excerpt[:1200],
                "confidence": 0.92,
                "evidence_type": "fact",
            }
        )
        n += 1

    if sales_excerpt:
        evidence.append(
            {
                "evidence_id": f"ev_db_{n:03d}",
                "source_type": "db_cleaned",
                "source": "nev_cleaned_metric",
                "title": f"{company_name} 产销与单车指标（清洗库）",
                "url_or_path": base_url,
                "published_at": today,
                "excerpt": sales_excerpt[:1200],
                "confidence": 0.9,
                "evidence_type": "fact",
            }
        )
        n += 1

    if legal_excerpt:
        evidence.append(
            {
                "evidence_id": f"ev_db_{n:03d}",
                "source_type": "db_cleaned",
                "source": "nev_cleaned_metric",
                "title": f"{company_name} 司法与合规摘录（清洗库）",
                "url_or_path": base_url,
                "published_at": today,
                "excerpt": legal_excerpt[:1200],
                "confidence": 0.85,
                "evidence_type": "fact",
            }
        )

    return evidence


def _try_mysql(question: str, time_range: Optional[str]) -> List[Dict[str, Any]]:
    db = SessionLocal()
    try:
        pairs = _distinct_pairs(db)
        if not pairs:
            return []
        resolved = _resolve_company(question, pairs)
        if not resolved:
            return []
        company_name, stock_code = resolved
        years = _parse_years(time_range)
        rows = (
            db.query(NevCleanedMetric)
            .filter(
                NevCleanedMetric.company_name == company_name,
                NevCleanedMetric.report_year.in_(list(years)),
            )
            .all()
        )
        if not rows:
            return []

        fin_excerpt = _summarize_block_orm(list(rows), "财务数据", _FIN_METRICS, years)
        sales_excerpt = _summarize_block_orm(list(rows), "销售质量数据", _SALES_METRICS, years)
        legal_excerpt = _summarize_block_orm(list(rows), "司法数据", _LEGAL_METRICS, years)

        if not (fin_excerpt or sales_excerpt or legal_excerpt):
            return []

        return _build_evidence_payload(
            company_name,
            stock_code,
            fin_excerpt,
            sales_excerpt,
            legal_excerpt,
            f"mysql://nev_cleaned_metric/{stock_code or 'NA'}",
        )
    finally:
        db.close()


def _try_json_cache(question: str, time_range: Optional[str]) -> List[Dict[str, Any]]:
    path = _cache_json_path()
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        logger.debug("nev cache json read failed: %s", e)
        return []
    if not isinstance(raw, list) or not raw:
        return []

    pairs = _pairs_from_dict_rows([x for x in raw if isinstance(x, dict)])
    if not pairs:
        return []

    resolved = _resolve_company(question, pairs)
    if not resolved:
        return []
    company_name, stock_code = resolved
    years = _parse_years(time_range)
    rows = [
        r
        for r in raw
        if isinstance(r, dict)
        and str(r.get("company_name") or "") == company_name
        and int(r.get("report_year") or 0) in years
    ]
    if not rows:
        return []

    fin_excerpt = _summarize_block_dict(rows, "财务数据", _FIN_METRICS, years)
    sales_excerpt = _summarize_block_dict(rows, "销售质量数据", _SALES_METRICS, years)
    legal_excerpt = _summarize_block_dict(rows, "司法数据", _LEGAL_METRICS, years)

    if not (fin_excerpt or sales_excerpt or legal_excerpt):
        return []

    return _build_evidence_payload(
        company_name,
        stock_code,
        fin_excerpt,
        sales_excerpt,
        legal_excerpt,
        f"file://nev_cleaned_cache.json#{stock_code or 'NA'}",
    )


def collect(question: str, time_range: Optional[str]) -> List[Dict[str, Any]]:
    try:
        ev = _try_mysql(question, time_range)
        if ev:
            return ev
    except Exception as e:
        logger.debug("cleaned_db mysql path skipped: %s", e)

    try:
        ev = _try_json_cache(question, time_range)
        if ev:
            return ev
    except Exception as e:
        logger.warning("cleaned_db json cache failed: %s", e)

    return []


class CleanedDBEvidenceService:
    def collect(self, question: str, time_range: Optional[str]) -> List[Dict[str, Any]]:
        return collect(question, time_range)


cleaned_db_evidence_service = CleanedDBEvidenceService()
