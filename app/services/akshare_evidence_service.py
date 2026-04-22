"""
AkShare 公开行情/财务片段 → 证据条目（非商用演示：网络失败时静默跳过）。
"""
from __future__ import annotations

import logging
import os
import re
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from app.core.config import settings

logger = logging.getLogger(__name__)

try:
    import akshare as ak  # type: ignore
except ImportError:  # pragma: no cover
    ak = None  # type: ignore
    logger.warning(
        "AkShare 未安装或导入失败，"
        "网络实时数据采集功能将不可用。"
        "如需启用，请运行: pip install akshare"
    )


def _get_market_prefix(symbol: str) -> str:
    """根据股票代码判断市场前缀

    规则：
    - 0/3 开头：深圳（sz）
    - 6 开头：上海（sh）
    - 4/8 开头：北交所（bj）
    """
    if symbol.startswith("6"):
        return "sh"  # 上海
    elif symbol.startswith(("0", "3")):
        return "sz"  # 深圳
    elif symbol.startswith(("4", "8")):
        return "bj"  # 北交所
    return "sz"  # 默认深圳


# (名称片段, 代码, 市场) —— 名称按长度降序在运行时匹配，避免「长名称」被短词误伤
_RAW_NAME_MAP: List[Tuple[str, str, str]] = [
    ("长城汽车", "601633", "a"),
    ("广汽集团", "601238", "a"),
    ("上汽集团", "600104", "a"),
    ("比亚迪", "002594", "a"),
    ("理想汽车", "02015", "hk"),
    ("小鹏汽车", "09868", "hk"),
    ("蔚来", "09866", "hk"),
    ("吉利", "00175", "hk"),
    ("吉利汽车", "00175", "hk"),
    ("特斯拉", "TSLA", "us"),
    ("理想", "02015", "hk"),
    ("小鹏", "09868", "hk"),
    ("长安", "000625", "a"),
    ("长城汽车", "601633", "a"),
]

_NAME_MAP = sorted(_RAW_NAME_MAP, key=lambda x: len(x[0]), reverse=True)


def _today_ymd() -> str:
    return datetime.now().strftime("%Y%m%d")


def _start_ymd(days: int) -> str:
    return (datetime.now() - timedelta(days=days)).strftime("%Y%m%d")


def _resolve_targets(question: str) -> List[Tuple[str, str, str]]:
    """返回 (symbol, market, label)，去重，最多 4 个标的。"""
    q = question or ""
    out: List[Tuple[str, str, str]] = []
    seen: set[str] = set()

    for m in re.finditer(r"(?<!\d)(\d{6})(?!\d)", q):
        code = m.group(1)
        if code[0] in "036":
            key = f"a:{code}"
            if key not in seen:
                seen.add(key)
                out.append((code, "a", code))

    for name, sym, mkt in _NAME_MAP:
        if len(out) >= 4:
            break
        if name in q:
            key = f"{mkt}:{sym}"
            if key not in seen:
                seen.add(key)
                out.append((sym, mkt, name))

    return out[:4]


def _df_excerpt_row(df: Any, max_chars: int = 420) -> str:
    if df is None or getattr(df, "empty", True):
        return ""
    try:
        tail = df.tail(3)
        lines = []
        for _, row in tail.iterrows():
            parts = [f"{k}={v}" for k, v in row.items() if v is not None and str(v) != "nan"]
            lines.append("; ".join(parts[:12]))
        text = " | ".join(lines)
        return text[:max_chars]
    except Exception:
        return ""


def _collect_a_share(symbol: str, label: str, bump: List[Dict]) -> None:
    if ak is None:
        return
    title_base = f"A股 {label}({symbol})"
    prefix = _get_market_prefix(symbol)
    try:
        df = ak.stock_individual_info_em(symbol=symbol)
        if df is not None and not df.empty:
            col_a, col_b = df.columns[0], df.columns[1]
            pairs = [f"{row[col_a]}:{row[col_b]}" for _, row in df.head(12).iterrows()]
            excerpt = "; ".join(pairs)[:520]
            evidence_id = f"ev_akshare_{uuid.uuid4().hex[:8]}"
            bump.append(
                {
                    "evidence_id": evidence_id,
                    "source_type": "web",
                    "source": "akshare_eastmoney_profile",
                    "title": f"{title_base} 基本资料",
                    "url_or_path": f"https://quote.eastmoney.com/{prefix}{symbol}.html",
                    "published_at": datetime.now().strftime("%Y-%m-%d"),
                    "excerpt": excerpt or f"{title_base} 基本资料（AkShare）",
                    "confidence": 0.72,
                    "evidence_type": "fact",
                }
            )
    except Exception:
        pass

    try:
        df = ak.stock_zh_a_hist(
            symbol=symbol,
            period="daily",
            start_date=_start_ymd(800),
            end_date=_today_ymd(),
            adjust="qfq",
        )
        ex = _df_excerpt_row(df, 400)
        if ex:
            evidence_id = f"ev_akshare_{uuid.uuid4().hex[:8]}"
            bump.append(
                {
                    "evidence_id": evidence_id,
                    "source_type": "web",
                    "source": "akshare_a_daily",
                    "title": f"{title_base} 近期日线（前复权）摘录",
                    "url_or_path": None,
                    "published_at": datetime.now().strftime("%Y-%m-%d"),
                    "excerpt": ex,
                    "confidence": 0.68,
                    "evidence_type": "fact",
                }
            )
    except Exception:
        pass

    try:
        df = ak.stock_news_em(symbol=symbol)
        if df is not None and not df.empty:
            row = df.iloc[0]
            keys = list(row.index)
            head = str(row.get(keys[0], "")).strip()
            body = str(row.get(keys[-1], "")).strip() if len(keys) > 1 else ""
            excerpt = (head + " — " + body)[:360] if body else head[:360]
            evidence_id = f"ev_akshare_{uuid.uuid4().hex[:8]}"
            bump.append(
                {
                    "evidence_id": evidence_id,
                    "source_type": "web",
                    "source": "akshare_eastmoney_news",
                    "title": f"{title_base} 相关资讯（东财）",
                    "url_or_path": None,
                    "published_at": datetime.now().strftime("%Y-%m-%d"),
                    "excerpt": excerpt or f"{title_base} 资讯",
                    "confidence": 0.62,
                    "evidence_type": "fact",
                }
            )
    except Exception:
        pass


def _hk_symbol_candidates(symbol: str) -> List[str]:
    """东财港股常见为 5 位代码（如 09868）；部分接口接受去前导零写法，多试几种。"""
    s = (symbol or "").strip()
    if not s:
        return []
    out: List[str] = []
    for x in (s, s.lstrip("0") or s, s.zfill(5) if s.isdigit() else s):
        if x and x not in out:
            out.append(x)
    return out


def _collect_hk_share(symbol: str, label: str, bump: List[Dict]) -> None:
    if ak is None:
        return
    title_base = f"港股 {label}({symbol})"
    df = None
    for cand in _hk_symbol_candidates(symbol):
        if df is not None and not getattr(df, "empty", True):
            break
        for adj in ("qfq", ""):
            try:
                df = ak.stock_hk_hist(
                    symbol=cand,
                    period="daily",
                    start_date=_start_ymd(800),
                    end_date=_today_ymd(),
                    adjust=adj,
                )
                if df is not None and not getattr(df, "empty", True):
                    break
            except Exception:
                df = None
        if df is not None and not getattr(df, "empty", True):
            break
    # 新浪港股日线，与东财接口互为备份
    if df is None or getattr(df, "empty", True):
        for cand in _hk_symbol_candidates(symbol):
            try:
                df = ak.stock_hk_daily(symbol=cand, adjust="")
                if df is not None and not getattr(df, "empty", True):
                    break
            except Exception:
                df = None
    ex = _df_excerpt_row(df, 400) if df is not None else ""
    if ex:
        bump.append(
            {
                "evidence_id": "",
                "source_type": "web",
                "source": "akshare_hk_daily",
                "title": f"{title_base} 近期日线摘录",
                "url_or_path": None,
                "published_at": _today_ymd(),
                "excerpt": ex,
                "confidence": 0.68,
                "evidence_type": "fact",
            }
        )


def _collect_us_share(symbol: str, label: str, bump: List[Dict]) -> None:
    if ak is None:
        return
    title_base = f"美股 {label}({symbol})"
    df = None
    try:
        df = ak.stock_us_hist(
            symbol=symbol,
            period="daily",
            start_date=_start_ymd(800),
            end_date=_today_ymd(),
            adjust="qfq",
        )
    except Exception:
        df = None
    if df is None or getattr(df, "empty", True):
        for adj in ("qfq", ""):
            try:
                df = ak.stock_us_daily(symbol=symbol, adjust=adj)
                if df is not None and not getattr(df, "empty", True):
                    break
            except Exception:
                df = None
    ex = _df_excerpt_row(df, 400) if df is not None else ""
    if ex:
        bump.append(
            {
                "evidence_id": "",
                "source_type": "web",
                "source": "akshare_us_daily",
                "title": f"{title_base} 近期日线摘录",
                "url_or_path": None,
                "published_at": _today_ymd(),
                "excerpt": ex,
                "confidence": 0.65,
                "evidence_type": "fact",
            }
        )


def collect_evidence(question: str, time_range: Optional[str] = None) -> List[Dict]:
    """
    根据问题中的代码/常见车企名，拉取 AkShare 可得的片段作为 web 证据。
    time_range 预留与本地检索对齐，当前实现以日线尾部摘录为主。
    """
    _ = time_range  # 预留：可按「近1年/近3年」收窄 start_date
    # 环境变量优先（避免与 Settings 解析不一致）
    if os.getenv("ENABLE_AKSHARE", "true").lower() in ("0", "false", "no"):
        return []
    if not settings.ENABLE_AKSHARE or ak is None:
        return []
    targets = _resolve_targets(question)
    q = question or ""
    # 小鹏港股 + 美股 ADR 双拉取，任一通道成功即可避免「完全无行情」
    seen_keys = {f"{m}:{s}" for s, m, _ in targets}
    if ("小鹏" in q or "小鹏汽车" in q) and "us:XPEV" not in seen_keys:
        targets.append(("XPEV", "us", "小鹏汽车(ADR)"))
    if not targets:
        return []

    raw: List[Dict] = []
    for sym, mkt, label in targets:
        if mkt == "a":
            _collect_a_share(sym, label, raw)
        elif mkt == "hk":
            _collect_hk_share(sym, label, raw)
        elif mkt == "us":
            _collect_us_share(sym, label, raw)

    out: List[Dict] = []
    n = 1
    for item in raw:
        if not item.get("excerpt"):
            continue
        row = dict(item)
        row["evidence_id"] = f"ev_ak_{n:03d}"
        n += 1
        out.append(row)
        if len(out) >= 10:
            break
    if targets and not out:
        logger.warning(
            "AkShare 未返回任何片段（可能网络不通或东财/新浪接口失败）。标的=%s",
            targets,
        )
    return out
